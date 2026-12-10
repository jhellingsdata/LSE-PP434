"""
Week 11, DS11_7: what kind of home is in this photo? The same question for many models.

Runs every model in RUNS over 120 openly licensed photos of homes in England (Wikimedia Commons), each labelled
by its Commons category: detached, semi-detached, terraced, bungalow or flats. Saves one row per answer, so
students can compare models without paying for the flagship runs.

    python weeks/week11/compare_images.py                 # everything (about $1, 10 minutes)
    python weeks/week11/compare_images.py --only luna     # just the runs whose label contains 'luna'
    python weeks/week11/compare_images.py --n 10          # a quick check on 10 photos

Safe to stop and re-run: answers already saved are skipped. Stops if the spend passes --budget.
Needs the flagship models switched on for --key (a Staff cohort), as for compare_models.py.

Reads weeks/week11/data/home_photos.csv; writes weeks/week11/data/image_comparison.csv.
"""
import argparse
import base64
import csv
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
PHOTOS = os.path.join(HERE, "data", "home_photos.csv")
OUT = os.path.join(HERE, "data", "image_comparison.csv")
GATEWAY = "https://4lchopwfjb5lyf2uilp3hmkb6a0ypaqg.lambda-url.eu-west-2.on.aws/v1"
USER_AGENT = "LSE PP434 course (teaching; github.com/jhellingsdata/LSE-PP434)"   # Wikimedia asks for one

# The prompt and schema used in DS11_7. Keep them identical, so students can check a few answers themselves.
TYPES = ["detached", "semi-detached", "terraced", "bungalow", "flats"]
PROMPT = ("What type of home is the main building in this photo? Choose one: "
          "detached (a house standing alone), semi-detached (one of a pair of houses joined by one wall), "
          "terraced (one of a row of three or more joined houses), bungalow (a one-storey house), "
          "flats (a block of flats or apartments).")
SCHEMA = {"type": "json_schema", "json_schema": {"name": "home", "strict": True, "schema": {
    "type": "object", "properties": {"type": {"type": "string", "enum": TYPES}},
    "required": ["type"], "additionalProperties": False}}}

# (label, model, reasoning_effort or None for the model's default, image detail or None for the default)
RUNS = [
    # Small and cheap
    ("gpt-4o-mini (2024)",                 "gpt-4o-mini",                  None,   None),
    ("gpt-6-luna, no reasoning",           "openai/gpt-6-luna",            "none", None),
    ("gpt-6-luna, no reasoning, low detail", "openai/gpt-6-luna",          "none", "low"),
    ("gpt-6-luna",                         "openai/gpt-6-luna",            None,   None),
    ("gemini-2.5-flash-lite",              "google/gemini-2.5-flash-lite", None,   None),
    ("claude-haiku-5.5, no reasoning",     "anthropic/claude-haiku-5.5",   "none", None),
    ("llama-4-scout",                      "meta-llama/llama-4-scout",     None,   None),
    # Mid-range
    ("gemini-3.8-flash",                   "google/gemini-3.8-flash",      None,   None),
    # Flagships (staff only)
    ("gpt-6.2-sol",                        "openai/gpt-6.2-sol",           None,   None),
    ("claude-opus-5.5",                    "anthropic/claude-opus-5.5",    None,   None),
]
FIELDS = ["run", "model", "reasoning_effort", "detail", "photo_id", "type", "answer", "correct", "cost", "seconds",
          "input_tokens", "output_tokens", "reply", "error"]


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def photo_data_url(photo):
    """The photo as a data URL (the image's bytes written as text), 500 pixels wide."""
    try:
        data = download(photo["image"])
    except Exception:
        data = download(photo["original"])            # a photo narrower than 500 pixels has no 500px copy
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def type_in(reply):
    """The home type in a reply: from the JSON if it parses, otherwise the first type word it mentions."""
    try:
        value = json.loads(reply).get("type")
        if value in TYPES:
            return value
    except Exception:
        pass
    text = (reply or "").lower()
    for word, home in [("semi", "semi-detached"), ("terrace", "terraced"), ("bungalow", "bungalow"),
                       ("flat", "flats"), ("apartment", "flats"), ("detached", "detached")]:
        if word in text:
            return home
    return None


def ask(client, run, photo, image):
    label, model, effort, detail = run
    picture = {"url": image} if detail is None else {"url": image, "detail": detail}
    messages = [{"role": "user", "content": [{"type": "text", "text": PROMPT},
                                             {"type": "image_url", "image_url": picture}]}]
    extra = {"reasoning_effort": effort} if effort else {}
    row = {"run": label, "model": model, "reasoning_effort": effort or "default", "detail": detail or "default",
           "photo_id": photo["photo_id"], "type": photo["type"]}
    start = time.time()
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=model, messages=messages, max_tokens=2000, response_format=SCHEMA, **extra)
        response = raw.parse()
        reply = response.choices[0].message.content or ""
        answer = type_in(reply)
        row.update(answer=answer, correct=answer == photo["type"], cost=float(raw.headers.get("x-request-cost") or 0),
                   seconds=round(time.time() - start, 2), input_tokens=response.usage.prompt_tokens,
                   output_tokens=response.usage.completion_tokens, reply=reply[:200], error="")
    except Exception as e:
        row.update(seconds=round(time.time() - start, 2), error=f"{type(e).__name__}: {str(e)[:200]}")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=os.environ.get("PP434_KEY", "jhellingsdata"), help="GitHub username")
    parser.add_argument("--url", default=GATEWAY)
    parser.add_argument("--n", type=int, default=120, help="how many photos")
    parser.add_argument("--only", help="only runs whose label contains this")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--budget", type=float, default=10, help="stop once this run has spent this many dollars")
    args = parser.parse_args()

    client = OpenAI(base_url=args.url, api_key=args.key, max_retries=4, timeout=180)
    photos = pd.read_csv(PHOTOS).head(args.n).to_dict("records")
    runs = [r for r in RUNS if not args.only or args.only in r[0]]

    done = set()
    if os.path.exists(OUT):
        old = pd.read_csv(OUT)
        good = old[old["error"].isna() | (old["error"] == "")]
        done = set(zip(good["run"], good["photo_id"]))
        good.to_csv(OUT, index=False)                                   # drop failed answers, to retry
    todo = [(run, p) for run in runs for p in photos if (run[0], p["photo_id"]) not in done]
    print(f"{len(runs)} runs × {len(photos)} photos: {len(todo)} answers to get ({len(done)} already saved)")

    print("Downloading the photos...")
    images = {}
    for p in photos:
        if any(p["photo_id"] == q["photo_id"] for _, q in todo):
            try:
                images[p["photo_id"]] = photo_data_url(p)
            except Exception as e:
                print(f"  photo {p['photo_id']} ({p['file']}): {e}")
            time.sleep(0.2)                                             # be polite to Wikimedia
    todo = [(run, p) for run, p in todo if p["photo_id"] in images]

    new_file = not os.path.exists(OUT)
    lock, spent, count, failed = threading.Lock(), 0.0, 0, 0
    with open(OUT, "a", newline="", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        futures = [pool.submit(ask, client, run, p, images[p["photo_id"]]) for run, p in todo]
        for future in as_completed(futures):
            row = future.result()
            with lock:
                writer.writerow(row)
                f.flush()
                spent += row.get("cost") or 0
                count += 1
                failed += bool(row["error"])
                if count % 100 == 0 or count == len(todo):
                    print(f"  {count}/{len(todo)} answers, ${spent:.2f} spent, {failed} failed")
                if row["error"] and "402" in row["error"]:
                    print("Over budget for this key: raise its max_cost (admin.py student ... --max).")
                    pool.shutdown(cancel_futures=True)
                    break
                if spent > args.budget:
                    print(f"Stopping: spent ${spent:.2f}, over --budget ${args.budget}. Re-run to carry on.")
                    pool.shutdown(cancel_futures=True)
                    break

    results = pd.read_csv(OUT)
    ok = results[results["error"].isna() | (results["error"] == "")]
    summary = (ok.groupby("run", sort=False)
                 .agg(answers=("correct", "size"), accuracy=("correct", "mean"), cost=("cost", "sum"),
                      seconds=("seconds", "median"), input_tokens=("input_tokens", "mean"))
                 .sort_values("cost"))
    summary["cost_per_1000"] = summary["cost"] / summary["answers"] * 1000
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    print(summary.round({"accuracy": 3, "cost": 4, "seconds": 1, "input_tokens": 0, "cost_per_1000": 3}))
    errors = results[results["error"].notna() & (results["error"] != "")]
    if len(errors):
        print(f"\n{len(errors)} failed answers (re-run to retry):")
        print(errors.groupby("run")["error"].first().str[:120])


if __name__ == "__main__":
    main()
