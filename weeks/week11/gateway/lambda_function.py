"""
PP434 LLM gateway: an OpenAI-compatible endpoint for students, backed by OpenRouter (and OpenAI, if wanted).

Students use the OpenAI Python library with their GitHub username as the key:

    from openai import OpenAI
    client = OpenAI(base_url="<this function's URL>/v1", api_key="<GitHub username>")
    client.chat.completions.create(model="anthropic/claude-haiku-4.5", messages=[...])   # any company, OpenRouter's names
    client.chat.completions.create(model="gpt-4o-mini", messages=[...])                 # OpenAI's own names still work
    client.embeddings.create(model="openai/text-embedding-3-small", input=[...])

The gateway checks the username and the student's budget in the RDS database, forwards the request with the course
key, records the cost, and returns the provider's response unchanged.

Two kinds of model name (the `provider` column of the models table):
    'openrouter'  OpenRouter's names, such as anthropic/claude-haiku-4.5. Sent to OpenRouter.
    'openai'      OpenAI's own names, such as gpt-4o-mini, with OpenAI's list prices. Code from 2025 uses these.
                  Sent to OpenRouter as openai/<name>, unless OPENAI_DIRECT is true, when they go to OpenAI itself.

Routes (with or without a /v1 prefix):
    POST /chat/completions    chat, images in, tool calls, structured output (no streaming)
    POST /embeddings          embeddings
    GET  /models              the models students may use, with prices
    GET  /usage               the student's spend and remaining budget
    GET  /menu-photos/<id>.jpg  one of DS11_9's class photos (m001 to m300), for registered students only

Settings (Lambda environment variables; nothing secret is written in this file):
    OPENROUTER_API_KEY        the course OpenRouter key
    OPENAI_API_KEY            the course OpenAI key (only needed if OPENAI_DIRECT is true)
    OPENAI_DIRECT             "true" sends OpenAI-named models to OpenAI directly (default "false": via OpenRouter)
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
    UPSTREAM_TIMEOUT          seconds to wait for the provider (default 110; keep below the Lambda timeout)
    MENU_PHOTOS_S3            where DS11_9's photos are, e.g. s3://<bucket>/teaching/menu-photos/ (unset: route off).
                              The Lambda's role needs s3:GetObject on that prefix.

Database tables (MySQL): students(student_id, name, max_cost), models(model_name, model_type, provider,
input_cost_per_million, cached_input_cost_per_million, output_cost_per_million, is_active, and optionally
input_modalities, image_input_cost_per_million, image_cost_per_image, staff_only),
requests(request_id, student_id, model_name, provider, input_tokens, output_tokens, cost, timestamp).
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request

import pymysql

MENU_PHOTOS = os.environ.get("MENU_PHOTOS_S3", "")
MENU_PHOTO_ID = re.compile(r"^m\d{3}$")
OPENROUTER = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENAI = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
TIMEOUT = int(os.environ.get("UPSTREAM_TIMEOUT", "110"))
ATTRIBUTION = {"HTTP-Referer": "https://github.com/jhellingsdata/LSE-PP434", "X-Title": "LSE PP434"}


# ============================================================================
# DATABASE
# ============================================================================

_connection = None


def db():
    """One connection per Lambda container, reused across requests while the container is warm."""
    global _connection
    if _connection is None or not _connection.open:
        _connection = pymysql.connect(
            host=os.environ["DB_HOST"], port=int(os.environ.get("DB_PORT") or "3306"),
            user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"], database=os.environ["DB_NAME"],
            connect_timeout=5, autocommit=True, cursorclass=pymysql.cursors.DictCursor)
    else:
        _connection.ping(reconnect=True)
    return _connection


def query(sql, args=(), one=False):
    with db().cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchone() if one else cursor.fetchall()


def get_student(student_id):
    return query("SELECT * FROM students WHERE student_id = %s", (student_id,), one=True)


def is_staff(student):
    """Course staff (cohort 'Staff ...') may also use models marked staff_only, e.g. pricey flagships for tests."""
    return str(student.get("cohort") or "").lower().startswith("staff")


def get_spent(student_id):
    row = query("SELECT COALESCE(SUM(cost), 0) AS spent FROM requests WHERE student_id = %s", (student_id,), one=True)
    return float(row["spent"])


def get_model(model_name, staff=False):
    model = query("SELECT * FROM models WHERE model_name = %s AND is_active = TRUE", (model_name,), one=True)
    return model if model and (staff or not model.get("staff_only")) else None


def active_models(staff=False):
    return [m for m in _active_models() if staff or not m.get("staff_only")]


def _active_models():
    return query("SELECT * FROM models WHERE is_active = TRUE "
                 "ORDER BY model_type, input_cost_per_million + output_cost_per_million")


def log_request(student_id, model_name, provider, input_tokens, output_tokens, cost):
    try:
        query("INSERT INTO requests (student_id, model_name, provider, input_tokens, output_tokens, cost) "
              "VALUES (%s, %s, %s, %s, %s, %s)", (student_id, model_name, provider, input_tokens, output_tokens, cost))
    except pymysql.err.OperationalError as e:
        if "provider" not in str(e):                             # the table predates the provider column
            raise
        query("INSERT INTO requests (student_id, model_name, input_tokens, output_tokens, cost) VALUES (%s, %s, %s, %s, %s)",
              (student_id, model_name, input_tokens, output_tokens, cost))


# ============================================================================
# RESPONSES (errors in OpenAI's format, so the OpenAI library shows the message)
# ============================================================================

def respond(status, body, headers=None):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", **(headers or {})},
            "body": json.dumps(body, default=float)}


def error(status, message, kind="invalid_request_error", **extra):
    # Status codes chosen so the OpenAI library does not retry: it retries 408, 409, 429 and 5xx.
    return respond(status, {"error": {"message": message, "type": kind, "code": status, **extra}})


# ============================================================================
# PROVIDERS
# ============================================================================

def route(model):
    """Where to send a model, and under which name: ('openrouter' | 'openai', upstream model name)."""
    name = model["model_name"]
    provider = model.get("provider") or ("openrouter" if "/" in name else "openai")
    if provider == "openai" and os.environ.get("OPENAI_DIRECT", "false").lower() == "true":
        return "openai", name.removeprefix("openai/")
    return "openrouter", name if "/" in name else "openai/" + name


def call_upstream(provider, path, payload):
    """POST to OpenRouter or OpenAI. Returns (status, body as dict)."""
    if provider == "openai":
        url, key, extra = OPENAI, os.environ["OPENAI_API_KEY"], {}
    else:
        url, key, extra = OPENROUTER, os.environ["OPENROUTER_API_KEY"], ATTRIBUTION
    request = urllib.request.Request(url + path, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", **extra})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"error": {"message": raw.decode(errors="replace")[:500], "code": e.code}}


def request_cost(usage, model):
    """The cost of one request in USD: OpenRouter's own figure if it sent one, otherwise from our price table."""
    usage = usage or {}
    if usage.get("cost") is not None:
        cost = float(usage["cost"])
        upstream = (usage.get("cost_details") or {}).get("upstream_inference_cost")
        if usage.get("is_byok") and upstream:                     # billed to our own provider key: count the real price too
            cost += float(upstream)
        return cost
    prompt = usage.get("prompt_tokens") or 0
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    completion = usage.get("completion_tokens") or 0
    return ((prompt - cached) * float(model["input_cost_per_million"])
            + cached * float(model["cached_input_cost_per_million"] or model["input_cost_per_million"])
            + completion * float(model["output_cost_per_million"])) / 1_000_000


# ============================================================================
# ROUTES
# ============================================================================

def forward(path, student, payload, model_type):
    """Check the model and the budget, forward to the provider, record the cost."""
    student_id = student["student_id"]
    model_name = payload.get("model")
    if not model_name:
        return error(400, "Add a model, for example model=\"openai/gpt-4o-mini\".")
    wants_embedding = model_type == "embedding"
    staff = is_staff(student)
    model = get_model(model_name, staff)
    if model is None or wants_embedding != (model["model_type"] == "embedding"):
        allowed = [m["model_name"] for m in active_models(staff) if (m["model_type"] == "embedding") == wants_embedding]
        return error(400, f"Model '{model_name}' isn't available on the course gateway. Try one of: {', '.join(allowed)}",
                     available_models=allowed)
    if payload.get("stream"):
        return error(400, "Streaming isn't supported on the course gateway: remove stream=True.")
    if model["model_type"] in ("image", "audio"):
        return error(400, f"'{model_name}' makes {model['model_type']}s, which the course gateway doesn't support. "
                          f"To read images, send them to a chat model that accepts images (see GET /models).")
    if not wants_embedding and has_images(payload) and not accepts_images(model):
        vision = [m["model_name"] for m in active_models(staff) if m["model_type"] == "text" and accepts_images(m)
                  and m.get("input_modalities")]
        return error(400, f"Model '{model_name}' can't read images. Try one of: {', '.join(vision)}",
                     available_models=vision)

    spent, max_cost = get_spent(student_id), float(student["max_cost"])
    if spent >= max_cost:
        return error(402, f"You've used ${spent:.2f} of your ${max_cost:.2f} course budget. Ask your class teacher "
                          f"if you need more, or use your own API key.", kind="budget_exceeded",
                     spent=round(spent, 4), max_cost=max_cost)

    provider, upstream_name = route(model)
    payload = {**payload, "model": upstream_name}
    if provider == "openrouter":
        payload["user"] = student_id                             # shows per-student use in OpenRouter's activity page
        if path == "/chat/completions":
            payload["usage"] = {"include": True}                 # ask OpenRouter to report the cost
    status, body = call_upstream(provider, path, payload)

    if status >= 400 or ("error" in body and not body.get("choices") and not body.get("data")):
        detail = body.get("error", body)
        message = detail.get("message", str(detail)) if isinstance(detail, dict) else str(detail)
        code = status if status >= 400 else int((detail.get("code") if isinstance(detail, dict) else 0) or 502)
        if code in (401, 402) or "quota" in message.lower():     # a problem with the course key, not the student
            print(f"COURSE KEY PROBLEM ({provider}, {code}): {message}")   # for a CloudWatch alarm on this text
            message = "The course API key has a problem (often: out of credit). Please tell your class teacher. (" + message + ")"
            code = 424                                           # not retried by the OpenAI library
        label = "OpenAI" if provider == "openai" else "OpenRouter"
        return error(code, f"{label}: {message}", kind="upstream_error")

    if model_name != upstream_name:
        body["model"] = model_name                               # answer under the name the student used
    usage = body.get("usage") or {}
    cost = request_cost(usage, model)
    input_tokens = usage.get("prompt_tokens") or 0
    output_tokens = usage.get("completion_tokens") or 0
    try:
        log_request(student_id, model_name, provider, input_tokens, output_tokens, cost)
        logged = "true"
    except Exception as e:                                       # never lose a paid-for answer because logging failed
        print(f"LOGGING FAILED for {student_id}, {model_name}, ${cost:.6f}: {e}")
        logged = "false"

    total = spent + cost
    return respond(200, body, headers={
        "X-Request-Cost": f"{cost:.6f}", "X-Total-Cost": f"{total:.6f}", "X-Max-Cost": f"{max_cost:.2f}",
        "X-Remaining-Budget": f"{max_cost - total:.6f}", "X-Provider": provider, "X-Logged": logged})


def has_images(payload):
    """Does any message include an image? (OpenAI's format: a content part of type image_url.)"""
    for message in payload.get("messages") or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list) and any(isinstance(part, dict) and part.get("type") in ("image_url", "input_image")
                                             for part in content):
            return True
    return False


def accepts_images(model):
    """True if the model reads images, or if we don't know (then the provider decides)."""
    modalities = model.get("input_modalities")
    return not modalities or "image" in modalities.split(",")


def list_models(staff=False):
    data = []
    for m in active_models(staff):
        row = {"id": m["model_name"], "object": "model",
               "owned_by": m["model_name"].split("/")[0] if "/" in m["model_name"] else "openai",
               "type": m["model_type"],
               "input_cost_per_million": float(m["input_cost_per_million"]),
               "output_cost_per_million": float(m["output_cost_per_million"])}
        if m.get("input_modalities"):
            row["input_modalities"] = m["input_modalities"].split(",")
        if m.get("image_input_cost_per_million") is not None:
            row["image_input_cost_per_million"] = float(m["image_input_cost_per_million"])
        if m.get("image_cost_per_image"):
            row["image_cost_per_image"] = float(m["image_cost_per_image"])
        data.append(row)
    return respond(200, {"object": "list", "data": data})


def usage(student):
    spent, max_cost = get_spent(student["student_id"]), float(student["max_cost"])
    return respond(200, {"student": student["student_id"], "spent": round(spent, 4), "max_cost": max_cost,
                         "remaining": round(max_cost - spent, 4)})


def menu_photo(photo_id):
    """One of DS11_9's class photos. They are Google Maps users' photos, so they're served only to registered
    students (the caller has already been checked), never from the public repository."""
    if not MENU_PHOTOS:
        return error(404, "The class photos aren't available on this gateway.", kind="not_found")
    if not MENU_PHOTO_ID.match(photo_id):
        return error(404, f"No class photo called '{photo_id}': ids run from m001 to m300.", kind="not_found")
    import boto3                                     # in every Lambda Python runtime; imported here for local tests
    bucket, prefix = MENU_PHOTOS.removeprefix("s3://").split("/", 1)
    try:
        data = boto3.client("s3").get_object(Bucket=bucket, Key=f"{prefix.rstrip('/')}/{photo_id}.jpg")["Body"].read()
    except Exception as e:
        print(f"PHOTO ERROR {photo_id}: {e!r}")
        return error(404, f"No class photo called '{photo_id}'.", kind="not_found")
    return {"statusCode": 200, "headers": {"Content-Type": "image/jpeg", "Cache-Control": "private, max-age=86400"},
            "body": base64.b64encode(data).decode(), "isBase64Encoded": True}


# ============================================================================
# HANDLER (Lambda Function URL or API Gateway HTTP API, payload format 2.0)
# ============================================================================

def lambda_handler(event, context):
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", "GET")
    path = (event.get("rawPath") or http.get("path") or "/").rstrip("/") or "/"
    for prefix in ("/api/v1", "/v1"):
        if path.startswith(prefix):
            path = path[len(prefix):] or "/"
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}

    if method == "GET" and path == "/":
        return respond(200, {"message": "PP434 LLM gateway. Use the OpenAI library with base_url set to this address "
                                        "plus /v1, and your GitHub username as the api_key."})

    # Who is asking? The key is the student's GitHub username
    student_id = headers.get("authorization", "").replace("Bearer ", "", 1).strip()
    if not student_id:
        return error(401, "Missing API key: set api_key to your GitHub username.", kind="authentication_error")
    try:
        student = get_student(student_id)
    except Exception as e:
        print(f"DATABASE ERROR: {e}")
        return error(503, "The course gateway can't reach its database. Please try again in a minute.", kind="server_error")
    if student is None:
        return error(401, f"'{student_id}' isn't registered on the course gateway. Use your GitHub username, "
                          f"as given on the course sheet.", kind="authentication_error")

    try:
        if method == "GET" and path == "/models":
            return list_models(is_staff(student))
        if method == "GET" and path == "/usage":
            return usage(student)
        if method == "GET" and path.startswith("/menu-photos/"):
            return menu_photo(path[len("/menu-photos/"):].removesuffix(".jpg"))
        if method == "POST" and path in ("/chat/completions", "/embeddings"):
            raw = event.get("body") or ""
            if event.get("isBase64Encoded"):
                raw = base64.b64decode(raw).decode()
            try:
                payload = json.loads(raw)
            except ValueError:
                return error(400, "The request body isn't valid JSON.")
            model_type = "embedding" if path == "/embeddings" else "text"
            return forward(path, student, payload, model_type)
        return error(404, f"No route for {method} {path}. Supported: POST /chat/completions, POST /embeddings, "
                          f"GET /models, GET /usage, GET /menu-photos/<id>.jpg.", kind="not_found")
    except Exception as e:
        print(f"UNEXPECTED ERROR for {student_id} on {path}: {e!r}")
        return error(500, f"Unexpected gateway error: {e}", kind="server_error")
