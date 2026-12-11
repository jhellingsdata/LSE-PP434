"""
Week 11, DS11_9: photos from Google Maps of UK cafes, pubs and restaurants. Two steps, a few cheap models:

  check    Does this photo show prices?                    3 models x 300 photos
  extract  What are the items and prices? (a fixed format)  3 models x 300 photos (all of them, so we can see what
           happens without the check in front)

    python weeks/week11/compare_menus.py                     # both steps (about $1, 10 minutes)
    python weeks/week11/compare_menus.py --step check --n 10 # a quick test of step 1 on 10 photos
    python weeks/week11/compare_menus.py --only luna         # just the runs whose label contains 'luna'

Safe to stop and re-run: answers already saved are skipped. Stops if the spend passes --budget.

Reads weeks/week11/data/menu_photos.csv and the photos in data_raw/menu_photos/class_photos/ (Google Maps users'
photos: not in the repository). Writes data_raw/menu_photos/results_check.csv and results_extract.csv; then run
make_menu_class_data.py to publish them, with venue names masked, as data/menu_check.csv and data/menu_extractions.csv.
"""
import argparse
import base64
import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
PHOTOS = os.path.join(HERE, "data", "menu_photos.csv")
PHOTO_DIR = os.path.join(HERE, "data_raw", "menu_photos", "class_photos")
OUT = {"check": os.path.join(HERE, "data_raw", "menu_photos", "results_check.csv"),
       "extract": os.path.join(HERE, "data_raw", "menu_photos", "results_extract.csv")}
GATEWAY = "https://4lchopwfjb5lyf2uilp3hmkb6a0ypaqg.lambda-url.eu-west-2.on.aws/v1"

# The prompts and schemas used in DS11_9. Keep them identical, so students can check a few answers themselves.
CHECK_PROMPT = ("Does this photo show at least one price for food or drink that a person could read? "
                "Menus, boards, screens, posters, price tags and price lists count, even if the photo is mainly of "
                "something else. A menu or board without prices doesn't count, and nor do opening hours, phone "
                "numbers or alcohol percentages.")
CHECK_SCHEMA = {"type": "json_schema", "json_schema": {"name": "prices", "strict": True, "schema": {
    "type": "object", "properties": {"shows_prices": {"type": "boolean"}},
    "required": ["shows_prices"], "additionalProperties": False}}}

EXTRACT_PROMPT = ("List every item in this photo that has a price you can read: food, drinks and deals. "
                  "Write each item's name as it is printed, and its price in pounds as a number (£4.50 is 4.5). "
                  "If an item has more than one price (sizes, or eat in and take away), list each price as its own "
                  "item, with the size in the name. If you can't read any prices, return an empty list.")
EXTRACT_SCHEMA = {"type": "json_schema", "json_schema": {"name": "menu", "strict": True, "schema": {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"item": {"type": "string"}, "price": {"type": "number"}},
        "required": ["item", "price"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False}}}

# (label, model, reasoning_effort or None for the model's default)
RUNS = {
    "check": [
        ("gpt-6-luna, no reasoning",       "openai/gpt-6-luna",            "none"),
        ("gemini-2.5-flash-lite",          "google/gemini-2.5-flash-lite", None),   # the research pipeline's model
        ("claude-haiku-5.5, no reasoning", "anthropic/claude-haiku-5.5",   "none"),
    ],
    "extract": [
        ("gpt-6-luna, no reasoning",       "openai/gpt-6-luna",            "none"),
        ("gemini-2.5-flash-lite",          "google/gemini-2.5-flash-lite", None),
        ("gemini-3.8-flash",               "google/gemini-3.8-flash",      None),   # mid-range, for comparison
    ],
}
FIELDS = {
    "check": ["run", "model", "reasoning_effort", "photo_id", "shows_prices", "answer", "correct", "cost", "seconds",
              "input_tokens", "output_tokens", "reply", "error"],
    "extract": ["run", "model", "reasoning_effort", "photo_id", "shows_prices", "n_items", "items", "cost", "seconds",
                "input_tokens", "output_tokens", "error"],
}


def photo_data_url(photo_id):
    with open(os.path.join(PHOTO_DIR, f"{photo_id}.jpg"), "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()


def ask(client, step, run, photo, image):
    label, model, effort = run
    prompt, schema = (CHECK_PROMPT, CHECK_SCHEMA) if step == "check" else (EXTRACT_PROMPT, EXTRACT_SCHEMA)
    messages = [{"role": "user", "content": [{"type": "text", "text": prompt},
                                             {"type": "image_url", "image_url": {"url": image}}]}]
    extra = {"reasoning_effort": effort} if effort else {}
    row = {"run": label, "model": model, "reasoning_effort": effort or "default", "photo_id": photo["photo_id"],
           "shows_prices": photo["shows_prices"]}
    start = time.time()
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=model, messages=messages, max_tokens=1000 if step == "check" else 16000, response_format=schema, **extra)
        response = raw.parse()
        reply = response.choices[0].message.content or ""
        row.update(cost=float(raw.headers.get("x-request-cost") or 0), seconds=round(time.time() - start, 2),
                   input_tokens=response.usage.prompt_tokens, output_tokens=response.usage.completion_tokens, error="")
        answer = json.loads(reply)                     # a reply cut off part-way isn't valid JSON: kept as an error
        if step == "check":
            row.update(answer=bool(answer["shows_prices"]), correct=bool(answer["shows_prices"]) == photo["shows_prices"],
                       reply=reply[:200])
        else:
            items = [{"item": i["item"], "price": i["price"]} for i in answer["items"]]
            row.update(n_items=len(items), items=json.dumps(items, ensure_ascii=False))
    except Exception as e:
        row.update(seconds=round(time.time() - start, 2), error=f"{type(e).__name__}: {str(e)[:200]}")
    return row


def run_step(step, client, photos, args):
    out, runs = OUT[step], [r for r in RUNS[step] if not args.only or args.only in r[0]]
    done = set()
    if os.path.exists(out):
        old = pd.read_csv(out, keep_default_na=False)
        good = old[old["error"] == ""]
        done = set(zip(good["run"], good["photo_id"]))
        good.to_csv(out, index=False)                                   # drop failed answers, to retry
    todo = [(run, p) for run in runs for p in photos if (run[0], p["photo_id"]) not in done]
    print(f"\n{step}: {len(runs)} runs x {len(photos)} photos: {len(todo)} answers to get ({len(done)} already saved)")
    images = {p["photo_id"]: photo_data_url(p["photo_id"]) for p in photos}

    new_file = not os.path.exists(out)
    lock, spent, count, failed = threading.Lock(), 0.0, 0, 0
    with open(out, "a", newline="", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        writer = csv.DictWriter(f, fieldnames=FIELDS[step])
        if new_file:
            writer.writeheader()
        futures = [pool.submit(ask, client, step, run, p, images[p["photo_id"]]) for run, p in todo]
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

    results = pd.read_csv(out, keep_default_na=False)
    ok = results[results["error"] == ""].copy()
    for col in ["cost", "seconds", "input_tokens", "output_tokens"]:
        ok[col] = pd.to_numeric(ok[col])
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    if step == "check":
        ok["correct"] = ok["correct"].astype(str) == "True"
        summary = ok.groupby("run", sort=False).agg(answers=("correct", "size"), accuracy=("correct", "mean"),
                                                    cost=("cost", "sum"), input_tokens=("input_tokens", "mean"))
    else:
        ok["n_items"] = pd.to_numeric(ok["n_items"])
        summary = ok.groupby("run", sort=False).agg(answers=("n_items", "size"), items=("n_items", "sum"),
                                                    cost=("cost", "sum"), output_tokens=("output_tokens", "mean"))
    summary["cost_per_1000"] = summary["cost"] / summary["answers"] * 1000
    print(summary.round(4))
    errors = results[results["error"] != ""]
    if len(errors):
        print(f"{len(errors)} failed answers (re-run to retry):")
        print(errors.groupby("run")["error"].first().str[:120])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=os.environ.get("PP434_KEY", "jhellingsdata"), help="GitHub username")
    parser.add_argument("--url", default=GATEWAY)
    parser.add_argument("--step", choices=["check", "extract", "both"], default="both")
    parser.add_argument("--n", type=int, default=300, help="how many photos")
    parser.add_argument("--only", help="only runs whose label contains this")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--budget", type=float, default=10, help="stop once a step has spent this many dollars")
    args = parser.parse_args()

    client = OpenAI(base_url=args.url, api_key=args.key, max_retries=4, timeout=180)
    photos = pd.read_csv(PHOTOS).head(args.n).to_dict("records")
    for step in (["check", "extract"] if args.step == "both" else [args.step]):
        run_step(step, client, photos, args)


if __name__ == "__main__":
    main()
