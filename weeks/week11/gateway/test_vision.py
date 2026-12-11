"""
Send one photo of a house to every model on the gateway that reads images, and compare the answers and the cost.
It runs the gateway on your own computer (like test_local.py), against the real database and OpenRouter.

    python weeks/week11/gateway/test_vision.py                         # every switched-on model that reads images
    python weeks/week11/gateway/test_vision.py --models gpt-6-luna anthropic/claude-haiku-5.5
    python weeks/week11/gateway/test_vision.py --detail low            # OpenAI's cheaper image setting
    python weeks/week11/gateway/test_vision.py --image my_photo.jpg    # your own photo (keep it under ~4 MB)

The default photo: semi-detached house, Coombe Road, Penzance (April 2024), by Mutney, CC0, Wikimedia Commons.
Expected answer: semi-detached, 2 storeys, a front garden, a chimney, no garage in view.
Costs about one cent for 20 models.
"""
import argparse
import base64
import json
import os
import sys
import urllib.request

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))
for lambda_name, env_name in [("DB_HOST", "AWS_RDS_HOST"), ("DB_PORT", "AWS_RDS_PORT"), ("DB_NAME", "AWS_RDS_DBNAME"),
                              ("DB_USER", "AWS_RDS_USER"), ("DB_PASSWORD", "AWS_RDS_PASSWORD")]:
    os.environ.setdefault(lambda_name, os.environ.get(env_name, ""))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lambda_function import lambda_handler  # noqa: E402

PHOTO = ("https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e6/"
         "Semi-detached_house%2C_Coombe_Road%2C_Penzance%2C_Cornwall_-_April_2024.jpg/"
         "960px-Semi-detached_house%2C_Coombe_Road%2C_Penzance%2C_Cornwall_-_April_2024.jpg")
EXPECTED = {"property_type": "semi-detached", "storeys": 2, "front_garden": True, "chimney": True, "garage": False}
PROMPT = """This is a photo from a property listing. Describe the main building as JSON with exactly these keys:
{"property_type": one of "detached", "semi-detached", "terraced", "flat", "bungalow", "other",
 "storeys": a number, "front_garden": true or false, "chimney": true or false, "garage": true or false}
Reply with the JSON only."""


def call(method, path, key, body=None):
    event = {"rawPath": path, "requestContext": {"http": {"method": method, "path": path}},
             "headers": {"authorization": f"Bearer {key}"}, "body": json.dumps(body) if body is not None else None}
    result = lambda_handler(event, None)
    return result["statusCode"], json.loads(result["body"]), result.get("headers", {})


def parse(text):
    text = (text or "").strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(text[text.find("{"): text.rfind("}") + 1])
    except ValueError:
        return None


parser = argparse.ArgumentParser()
parser.add_argument("--student", default="jhellingsdata")
parser.add_argument("--models", nargs="*")
parser.add_argument("--image", help="a local JPEG or PNG instead of the default photo")
parser.add_argument("--detail", choices=["auto", "low", "high"], default="auto")
args = parser.parse_args()

if args.image:
    raw, kind = open(args.image, "rb").read(), "png" if args.image.lower().endswith(".png") else "jpeg"
else:
    request = urllib.request.Request(PHOTO, headers={"User-Agent": "LSE-PP434-course-test/1.0 (teaching)"})
    raw, kind = urllib.request.urlopen(request, timeout=30).read(), "jpeg"
image_url = f"data:image/{kind};base64,{base64.b64encode(raw).decode()}"
print(f"Image: {len(raw) / 1024:.0f} KB ({len(image_url) / 1024:.0f} KB as base64). Detail: {args.detail}\n")

status, body, _ = call("GET", "/v1/models", args.student)
if status != 200:
    sys.exit(f"Couldn't list models: {body}")
readers = [m["id"] for m in body["data"] if m["type"] == "text" and "image" in m.get("input_modalities", [])]
models = args.models or readers
if not args.models:
    unknown = [m["id"] for m in body["data"] if m["type"] == "text" and not m.get("input_modalities")]
    if unknown:
        print("Not tested (the table doesn't say whether they read images; run admin.py migrate and models --apply):",
              ", ".join(unknown), "\n")

print(f"{'model':<34} {'tokens in':>9} {'out':>5} {'cost':>10} {'per 1,000':>10}  answer")
total = 0
for model in models:
    status, body, headers = call("POST", "/v1/chat/completions", args.student, {
        "model": model, "max_tokens": 1500,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": image_url} | ({"detail": args.detail} if args.detail != "auto" else {})}]}]})
    if status != 200:
        print(f"{model:<34} failed ({status}): {body.get('error', {}).get('message', body)[:110]}")
        continue
    usage = body.get("usage") or {}
    cost = float(headers.get("X-Request-Cost", 0))
    total += cost
    answer = parse(body["choices"][0]["message"].get("content"))
    if answer is None:
        verdict = "no JSON: " + (body["choices"][0]["message"].get("content") or "")[:60].replace("\n", " ")
    else:
        wrong = [k for k, v in EXPECTED.items() if str(answer.get(k)).lower() != str(v).lower()]
        verdict = "all correct" if not wrong else "wrong: " + ", ".join(f"{k}={answer.get(k)}" for k in wrong)
    print(f"{model:<34} {usage.get('prompt_tokens', 0):>9,} {usage.get('completion_tokens', 0):>5} "
          f"${cost:>9.6f} ${cost * 1000:>9.2f}  {verdict}")
print(f"\nTotal for this run: ${total:.4f}")
