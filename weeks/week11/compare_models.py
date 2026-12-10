"""
Week 11, DS11_2: the same task for many models. Which party gave this Commons speech?

Runs every model in RUNS over 200 post-election speeches (100 Conservative, 100 Labour) through the course
gateway, and saves one row per answer. The notebook loads the results, so students don't pay for flagship runs.

    python weeks/week11/compare_models.py                 # everything (about $10-15, 15-25 minutes)
    python weeks/week11/compare_models.py --only luna     # just the runs whose label contains 'luna'
    python weeks/week11/compare_models.py --n 20          # a quick check on 20 speeches

Safe to stop and re-run: answers already saved are skipped. Stops if the spend passes --budget.
Needs the flagship models switched on first (admin.py models --apply), and a big enough max_cost for --key.

Writes weeks/week11/data/hansard_llm_test.csv (the speeches) and weeks/week11/data/model_comparison.csv.
"""
import argparse
import csv
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
SPEECHES = os.path.join(HERE, "..", "week10", "data", "hansard", "speeches_sample.parquet")
TEST = os.path.join(HERE, "data", "hansard_llm_test.csv")
OUT = os.path.join(HERE, "data", "model_comparison.csv")
GATEWAY = "https://4lchopwfjb5lyf2uilp3hmkb6a0ypaqg.lambda-url.eu-west-2.on.aws/v1"

# The prompt used in DS11_2. Keep them identical, so students can check a few of these answers themselves.
SYSTEM = ("You are an expert on UK politics. Labour has been in government since the general election of "
          "July 2024; the Conservatives are the official opposition.")
QUESTION = ("Which party is the MP who made this House of Commons speech from? "
            "Answer with one word: Conservative or Labour.\n\nDate: {date}\nSpeech: {text}")

# (label, model, reasoning_effort or None for the model's default, give the system prompt?)
RUNS = [
    # Small and cheap
    ("gpt-4o-mini (2025 default)",       "gpt-4o-mini",                  None,   True),
    ("gpt-6-luna",                       "gpt-6-luna",                   None,   True),
    ("gpt-6-luna, no reasoning",         "gpt-6-luna",                   "none", True),
    ("gemini-2.5-flash-lite",            "google/gemini-2.5-flash-lite", None,   True),
    ("claude-haiku-5.5",                 "anthropic/claude-haiku-5.5",   None,   True),
    ("claude-haiku-5.5, no reasoning",   "anthropic/claude-haiku-5.5",   "none", True),
    ("deepseek-v4.1-flash",              "deepseek/deepseek-v4.1-flash", None,   True),
    ("qwen4-35b-a3b",                    "qwen/qwen4-35b-a3b",           None,   True),
    ("mistral-small",                    "mistralai/mistral-small-2603", None,   True),
    ("llama-4-scout",                    "meta-llama/llama-4-scout",     None,   True),
    # Mid-range
    ("gpt-5-mini",                       "gpt-5-mini",                   None,   True),
    ("claude-haiku-4.5",                 "anthropic/claude-haiku-4.5",   None,   True),
    ("gemini-3.8-flash",                 "google/gemini-3.8-flash",      None,   True),
    ("grok-4.3",                         "x-ai/grok-4.3",                None,   True),
    # Flagships
    ("gpt-6.2-sol",                      "openai/gpt-6.2-sol",           None,   True),
    ("gpt-6.2-astra",                    "openai/gpt-6.2-astra",         None,   True),
    ("claude-sonnet-5.5",                "anthropic/claude-sonnet-5.5",  None,   True),
    ("claude-opus-5.5",                  "anthropic/claude-opus-5.5",    None,   True),
    # Without the system prompt: the model isn't told who is in government
    ("gpt-6-luna, no reasoning, no context", "gpt-6-luna",               "none", False),
    ("gpt-6-luna, no context",           "gpt-6-luna",                   None,   False),
    ("claude-opus-5.5, no context",      "anthropic/claude-opus-5.5",    None,   False),
    ("gpt-6.2-astra, no context",        "openai/gpt-6.2-astra",         None,   False),
]
FIELDS = ["run", "model", "reasoning_effort", "context", "speech_id", "party", "answer", "correct", "cost",
          "seconds", "input_tokens", "output_tokens", "reasoning_tokens", "reply", "error"]


def test_set(n):
    """100 Conservative and 100 Labour speeches from after the 2024 election, 60 to 250 words long."""
    if os.path.exists(TEST):
        test = pd.read_csv(TEST)
    else:
        speeches = pd.read_parquet(SPEECHES)
        after = speeches[(speeches["date"] >= "2024-07-09") & speeches["words"].between(60, 250)]
        test = pd.concat([after[after["party"] == p].sample(100, random_state=434) for p in ["Conservative", "Labour"]])
        test = test.sample(frac=1, random_state=434)
        test = test[["speech_id", "date", "party", "speaker", "speaker_group", "in_government", "debate", "words", "text"]]
        test["date"] = test["date"].dt.strftime("%Y-%m-%d")
        os.makedirs(os.path.dirname(TEST), exist_ok=True)
        test.to_csv(TEST, index=False)
        print(f"Saved the {len(test)} test speeches to {TEST}")
    return test.head(n)


def party_in(reply):
    """'Conservative', 'Labour', or None: whichever party the reply names first."""
    text = (reply or "").lower()
    found = [(text.find(word), party) for word, party in [("conservative", "Conservative"), ("labour", "Labour")]
             if word in text]
    return min(found)[1] if found else None


def ask(client, run, speech):
    label, model, effort, context = run
    messages = [{"role": "user", "content": QUESTION.format(date=speech["date"], text=speech["text"])}]
    if context:
        messages.insert(0, {"role": "system", "content": SYSTEM})
    extra = {"reasoning_effort": effort} if effort else {}
    row = {"run": label, "model": model, "reasoning_effort": effort or "default", "context": context,
           "speech_id": speech["speech_id"], "party": speech["party"]}
    start = time.time()
    try:
        raw = client.chat.completions.with_raw_response.create(model=model, messages=messages, max_tokens=2000, **extra)
        response = raw.parse()
        reply = response.choices[0].message.content or ""
        usage = response.usage
        details = getattr(usage, "completion_tokens_details", None)
        answer = party_in(reply)
        row.update(answer=answer, correct=answer == speech["party"], cost=float(raw.headers.get("x-request-cost") or 0),
                   seconds=round(time.time() - start, 2), input_tokens=usage.prompt_tokens,
                   output_tokens=usage.completion_tokens,
                   reasoning_tokens=(getattr(details, "reasoning_tokens", 0) or 0) if details else 0,
                   reply=reply[:300], error="")
    except Exception as e:
        row.update(seconds=round(time.time() - start, 2), error=f"{type(e).__name__}: {str(e)[:200]}")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=os.environ.get("PP434_KEY", "jhellingsdata"), help="GitHub username")
    parser.add_argument("--url", default=GATEWAY)
    parser.add_argument("--n", type=int, default=200, help="how many test speeches")
    parser.add_argument("--only", help="only runs whose label contains this")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--budget", type=float, default=20, help="stop once this run has spent this many dollars")
    args = parser.parse_args()

    client = OpenAI(base_url=args.url, api_key=args.key, max_retries=4, timeout=180)
    speeches = test_set(args.n).to_dict("records")
    runs = [r for r in RUNS if not args.only or args.only in r[0]]

    done = set()
    if os.path.exists(OUT):
        old = pd.read_csv(OUT)
        good = old[old["error"].isna() | (old["error"] == "")]
        done = set(zip(good["run"], good["speech_id"]))
        old[old["error"].isna() | (old["error"] == "")].to_csv(OUT, index=False)   # drop failed answers, to retry
    todo = [(run, s) for run in runs for s in speeches if (run[0], s["speech_id"]) not in done]
    print(f"{len(runs)} runs × {len(speeches)} speeches: {len(todo)} answers to get ({len(done)} already saved)")

    new_file = not os.path.exists(OUT)
    lock, spent, count, failed = threading.Lock(), 0.0, 0, 0
    with open(OUT, "a", newline="", encoding="utf-8") as f, ThreadPoolExecutor(args.workers) as pool:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        futures = [pool.submit(ask, client, run, s) for run, s in todo]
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
                      seconds=("seconds", "median"), output_tokens=("output_tokens", "mean"))
                 .sort_values("cost"))
    summary["cost_per_1000"] = summary["cost"] / summary["answers"] * 1000
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    print(summary.round({"accuracy": 3, "cost": 4, "seconds": 1, "output_tokens": 0, "cost_per_1000": 3}))
    errors = results[results["error"].notna() & (results["error"] != "")]
    if len(errors):
        print(f"\n{len(errors)} failed answers (re-run to retry):")
        print(errors.groupby("run")["error"].first().str[:120])


if __name__ == "__main__":
    main()
