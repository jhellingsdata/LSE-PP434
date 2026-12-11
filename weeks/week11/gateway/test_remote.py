"""
Test the deployed gateway the way a student would: the OpenAI library, a GitHub username as the key.

    python weeks/week11/gateway/test_remote.py https://<function-url>.lambda-url.eu-west-2.on.aws
    python weeks/week11/gateway/test_remote.py https://<function-url> --old https://qkn7siqnh6.execute-api.eu-west-2.amazonaws.com/

Five small requests (well under a cent), plus one through last year's address if you give --old.
"""
import argparse
import base64
import json
import time
import urllib.error
import urllib.request

from openai import OpenAI

PHOTO = ("https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e6/"
         "Semi-detached_house%2C_Coombe_Road%2C_Penzance%2C_Cornwall_-_April_2024.jpg/"
         "960px-Semi-detached_house%2C_Coombe_Road%2C_Penzance%2C_Cornwall_-_April_2024.jpg")

parser = argparse.ArgumentParser()
parser.add_argument("url", help="the Function URL")
parser.add_argument("--old", help="last year's API Gateway address, to check 2025 code still works")
parser.add_argument("--key", default="jhellingsdata")
args = parser.parse_args()
base = args.url.rstrip("/")


def run(label, fn):
    start = time.time()
    try:
        detail = fn()
        print(f"OK    {label} ({time.time() - start:.1f}s): {detail}")
    except Exception as e:
        print(f"FAIL  {label} ({time.time() - start:.1f}s): {type(e).__name__}: {str(e)[:200]}")


def get(path):
    request = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {args.key}"})
    return json.loads(urllib.request.urlopen(request, timeout=30).read())


client = OpenAI(base_url=base + "/v1", api_key=args.key)


def chat(c, model, content, **extra):
    raw = c.chat.completions.with_raw_response.create(model=model, messages=[{"role": "user", "content": content}], **extra)
    reply = raw.parse().choices[0].message.content.strip().replace("\n", " ")
    return f"{reply[:60]!r}  cost ${float(raw.headers.get('x-request-cost', 0)):.6f}, remaining ${float(raw.headers.get('x-remaining-budget', 0)):.4f}"


run("usage", lambda: get("/v1/usage"))
run("models", lambda: f"{len(get('/v1/models')['data'])} models switched on")
run("chat, OpenAI name", lambda: chat(client, "gpt-6-luna", "Say hello in five words."))
run("chat, another company", lambda: chat(client, "anthropic/claude-haiku-5.5", "Say hello in five words."))
run("embeddings", lambda: f"{len(client.embeddings.create(model='openai/text-embedding-3-small', input=['left behind']).data[0].embedding)} dimensions")


def image():
    request = urllib.request.Request(PHOTO, headers={"User-Agent": "LSE-PP434-course-test/1.0 (teaching)"})
    photo = base64.b64encode(urllib.request.urlopen(request, timeout=30).read()).decode()
    return chat(client, "gpt-6-luna", [
        {"type": "text", "text": "Is this house detached, semi-detached or terraced? One word."},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{photo}"}}])


run("image", image)


def class_photo():
    """DS11_9's photo route: a registered key gets a JPEG; a bad id gets 404 (so nothing else can be fetched)."""
    request = urllib.request.Request(base + "/v1/menu-photos/m001.jpg", headers={"Authorization": f"Bearer {args.key}"})
    reply = urllib.request.urlopen(request, timeout=30)
    data, kind = reply.read(), reply.headers.get("Content-Type")
    assert kind == "image/jpeg" and data[:3] == b"\xff\xd8\xff", f"not a JPEG: {kind}"
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/v1/menu-photos/p001.jpg",
                                                      headers={"Authorization": f"Bearer {args.key}"}), timeout=30)
        raise AssertionError("a bad photo id was served")
    except urllib.error.HTTPError as e:
        assert e.code == 404, e.code
    return f"m001: {len(data):,} bytes of JPEG; a bad id gets 404"


run("class photo (DS11_9)", class_photo)
if args.old:
    old = OpenAI(base_url=args.old, api_key=args.key)          # exactly as in 2025's notebooks
    run("2025 code via the old address", lambda: chat(old, "gpt-4o-mini", "Say hello in five words."))
