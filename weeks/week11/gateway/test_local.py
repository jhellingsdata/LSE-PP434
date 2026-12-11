"""
Run the gateway on your own computer, against the real database and OpenRouter, before deploying it.
Every test that reaches OpenRouter asks for a few tokens only: the whole run costs well under a cent.

    python weeks/week11/gateway/test_local.py                 # uses the student 'jhellingsdata'
    python weeks/week11/gateway/test_local.py --student someone
"""
import argparse
import json
import os
import sys

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))
# The Lambda reads DB_* names; .env has AWS_RDS_* names
for lambda_name, env_name in [("DB_HOST", "AWS_RDS_HOST"), ("DB_PORT", "AWS_RDS_PORT"), ("DB_NAME", "AWS_RDS_DBNAME"),
                              ("DB_USER", "AWS_RDS_USER"), ("DB_PASSWORD", "AWS_RDS_PASSWORD")]:
    os.environ.setdefault(lambda_name, os.environ.get(env_name, ""))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lambda_function import lambda_handler  # noqa: E402


def call(method, path, key, body=None):
    event = {"rawPath": path, "requestContext": {"http": {"method": method, "path": path}},
             "headers": {"authorization": f"Bearer {key}"} if key else {},
             "body": json.dumps(body) if body is not None else None, "isBase64Encoded": False}
    result = lambda_handler(event, None)
    return result["statusCode"], json.loads(result["body"]), result.get("headers", {})


def check(label, status, body, headers, expect):
    ok = "OK  " if status == expect else "FAIL"
    detail = body.get("error", {}).get("message") if "error" in body else ""
    cost = f"  cost ${float(headers['X-Request-Cost']):.6f}, remaining ${float(headers['X-Remaining-Budget']):.4f}" \
        if "X-Request-Cost" in headers else ""
    print(f"{ok} {label}: {status}{cost} {detail[:150]}")
    return body


parser = argparse.ArgumentParser()
parser.add_argument("--student", default="jhellingsdata")
parser.add_argument("--chat-model", default="openai/gpt-4o-mini")
parser.add_argument("--embedding-model", default="openai/text-embedding-3-small")
parser.add_argument("--other-model", default="anthropic/claude-haiku-4.5")
args = parser.parse_args()
me = args.student

status, body, headers = call("GET", "/v1/usage", me)
check("usage", status, body, headers, 200)
print("    ", body)

status, body, headers = call("GET", "/v1/models", me)
check("models", status, body, headers, 200)
print("     active:", [m["id"] for m in body.get("data", [])])

status, body, headers = call("POST", "/v1/chat/completions", me, {
    "model": args.chat_model, "max_tokens": 20,
    "messages": [{"role": "user", "content": "Say hello in five words."}]})
check("chat", status, body, headers, 200)
if status == 200:
    print("     reply:", body["choices"][0]["message"]["content"], "| usage:", body.get("usage"))

# Last year's student code: no /v1 in the address, and OpenAI's own model name
status, body, headers = call("POST", "/chat/completions", me, {
    "model": "gpt-4o-mini", "max_tokens": 20,
    "messages": [{"role": "system", "content": "You are a critically acclaimed poet."},
                 {"role": "user", "content": "Say hello in five words."}]})
check("2025-style code (gpt-4o-mini, no /v1)", status, body, headers, 200)
if status == 200:
    print("     reply:", body["choices"][0]["message"]["content"], "| via:", headers.get("X-Provider"))

status, body, headers = call("POST", "/v1/chat/completions", me, {
    "model": args.other_model, "max_tokens": 20,
    "messages": [{"role": "user", "content": "Say hello in five words."}]})
check(f"another company ({args.other_model})", status, body, headers, 200)
if status == 200:
    print("     reply:", body["choices"][0]["message"]["content"])

status, body, headers = call("POST", "/v1/embeddings", me, {
    "model": args.embedding_model, "input": ["levelling up", "left behind"]})
check("embeddings", status, body, headers, 200)
if status == 200:
    print("     dimensions:", len(body["data"][0]["embedding"]), "| usage:", body.get("usage"))

# Things that should be refused, without reaching OpenRouter
check("unknown student", *call("POST", "/v1/chat/completions", "not-a-real-student-xyz", {"model": args.chat_model}), 401)
check("no key", *call("POST", "/v1/chat/completions", None, {"model": args.chat_model}), 401)
check("model not on the list", *call("POST", "/v1/chat/completions", me, {"model": "openai/gpt-4", "messages": []}), 400)
check("embedding model in chat", *call("POST", "/v1/chat/completions", me, {"model": args.embedding_model, "messages": []}), 400)
check("streaming", *call("POST", "/v1/chat/completions", me, {"model": args.chat_model, "stream": True, "messages": []}), 400)
check("unknown route", *call("POST", "/v1/images/generations", me, {}), 404)
