"""
Week 11, DS11_4: a language model checks the place names that DS10_10's dictionary search found.

For every place name found in a Commons speech that says 'left behind' (about 6,000 matches), send the
text around the match to a cheap model and ask: is this really the place? Is the place described as left behind?
Then, on 120 matches we labelled by hand, compare models and how much text to send.

    python weeks/week11/check_places.py                 # everything (about $2, 10-15 minutes)
    python weeks/week11/check_places.py --only compare  # just the comparison on the 120 labelled matches
    python weeks/week11/check_places.py --n 50          # a quick check: the first 50 matches only

Safe to stop and re-run: answers already saved are skipped. Needs the staff models for the comparison.

Reads  weeks/week10/data/hansard/left_behind.parquet, place_names.csv; weeks/week11/data/place_labels.csv
Writes weeks/week11/data/place_matches.csv, place_checks.csv, place_checks_compare.csv
"""
import argparse
import csv
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
HANSARD = os.path.join(HERE, "..", "week10", "data", "hansard")
DATA = os.path.join(HERE, "data")
MATCHES = os.path.join(DATA, "place_matches.csv")
LABELS = os.path.join(DATA, "place_labels.csv")
CHECKS = os.path.join(DATA, "place_checks.csv")
COMPARE = os.path.join(DATA, "place_checks_compare.csv")
GATEWAY = "https://4lchopwfjb5lyf2uilp3hmkb6a0ypaqg.lambda-url.eu-west-2.on.aws/v1"

# ---- The prompt and schema used in DS11_4 (keep them identical)
SYSTEM = ("You check the results of a keyword search of UK House of Commons speeches. You are given a passage "
          "from one speech, with one place name marked [[like this]].")
QUESTION = """Place name: {match} (the council area of {name})
Passage: {context}

Answer two questions about the marked name.
1. is_place: does [[{match}]] here refer to the place: the council area of {name}, or a town or area within it (its council or mayor count too)? Answer false if it is part of how an MP is addressed ('the Member for {match} ...'), part of 'Second Reading' or another phrase that isn't about the place, the name of an organisation, club, agreement or building, a person's name, or a different place whose name contains it.
2. left_behind: does the speaker describe this place as left behind, deprived, neglected or struggling? A passing mention, or news of investment in the place, is not enough on its own. If is_place is false, answer false.

First give your reason in at most 15 words."""
SCHEMA = {"type": "json_schema", "json_schema": {"name": "place_check", "strict": True, "schema": {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "is_place": {"type": "boolean"}, "left_behind": {"type": "boolean"}},
    "required": ["reason", "is_place", "left_behind"], "additionalProperties": False}}}

# ---- DS10_10's dictionary search and hand-written rules
SEAT = r"[A-Z][\w'’-]*(?:,? (?:and |upon |on |with |of |the |in )?[A-Z][\w'’-]*){0,4}"
NAME = r" \((?:[A-Z][\w.'’-]*\.? ?){2,5}\)"
MEMBER_FOR = re.compile(r"(?:Member|MP)s? for " + SEAT + "(?:" + NAME + ")?")
MEMBER_LIST = re.compile(r"(?:,|\band) for " + SEAT + NAME)
RULES = {"Reading": r"(?<!First )(?<!Second )(?<!Third )(?<!second )(?<!third )Reading",
         "Lancaster": r"(?<!Duchy of )Lancaster", "Cornwall": r"(?<!Duchy of )Cornwall",
         "Rother": r"Rother(?! Valley)", "York": r"(?<!New )York"}


def window(text, start, end, chars):
    """The text around a match, cut at spaces, with the match marked [[like this]]. chars=None: the whole speech."""
    a, b = (0, len(text)) if chars is None else (max(0, start - chars), min(len(text), end + chars))
    if a > 0:
        a = text.find(" ", a) + 1
    if b < len(text):
        b = max(text.rfind(" ", 0, b), end)
    return (("..." if a > 0 else "") + text[a:start] + "[[" + text[start:end] + "]]" + text[end:b]
            + ("..." if b < len(text) else ""))


def find_matches():
    speeches = pd.read_parquet(os.path.join(HANSARD, "left_behind.parquet"))
    speeches = speeches[speeches["text"].str.contains(r"left[- ]behind", case=False)]
    places = pd.read_csv(os.path.join(HANSARD, "place_names.csv"))
    names = sorted(places["match"], key=len, reverse=True)
    pattern = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b")
    ruled = re.compile(r"\b(" + "|".join(RULES.get(n, re.escape(n)) for n in names) + r")\b")
    to_geo = dict(zip(places["match"], places["geo_id"]))
    to_name = dict(zip(places["geo_id"], places["name"]))
    blank = lambda m: " " * len(m.group())                    # keep positions, so matches line up
    rows = []
    for _, s in speeches.iterrows():
        text = s["text"]
        kept = {m.start() for m in ruled.finditer(MEMBER_LIST.sub(blank, MEMBER_FOR.sub(blank, text)))}
        for m in pattern.finditer(text):
            rows.append({"match_id": f"{s['speech_id']}:{m.start()}", "speech_id": s["speech_id"],
                         "date": s["date"].strftime("%Y-%m-%d"), "speaker": s["speaker"], "party": s["party"],
                         "speaker_group": s["speaker_group"], "match": m.group(), "geo_id": to_geo[m.group()],
                         "name": to_name[to_geo[m.group()]], "rules_keep": m.start() in kept,
                         "start": m.start(), "end": m.end(), "context": window(text, m.start(), m.end(), 300)})
    matches = pd.DataFrame(rows)
    texts = speeches.set_index("speech_id")["text"]
    return matches, texts


def check(client, match, name, context, model, effort):
    extra = {"reasoning_effort": effort} if effort else {}
    start = time.time()
    raw = client.chat.completions.with_raw_response.create(
        model=model, max_tokens=3000, response_format=SCHEMA, **extra,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": QUESTION.format(match=match, name=name, context=context)}])
    response = raw.parse()
    answer = json.loads(response.choices[0].message.content)
    return {**answer, "cost": float(raw.headers.get("x-request-cost") or 0), "seconds": round(time.time() - start, 2),
            "input_tokens": response.usage.prompt_tokens, "output_tokens": response.usage.completion_tokens}


def run(client, jobs, path, fields, workers, budget):
    """jobs: list of (key dict, match, council name, context, model, effort). Appends answers to path; skips ones already there."""
    done = set()
    if os.path.exists(path):
        old = pd.read_csv(path)
        old = old[old["error"].isna() | (old["error"] == "")]
        done = set(zip(old["run"], old["match_id"]))
        old.to_csv(path, index=False)
    jobs = [j for j in jobs if (j[0]["run"], j[0]["match_id"]) not in done]
    print(f"{os.path.basename(path)}: {len(jobs)} answers to get ({len(done)} already saved)")
    if not jobs:
        return
    new = not os.path.exists(path)
    lock, spent, count = threading.Lock(), 0.0, 0
    with open(path, "a", newline="", encoding="utf-8") as f, ThreadPoolExecutor(workers) as pool:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            writer.writeheader()

        def one(job):
            key, match, name, context, model, effort = job
            try:
                return {**key, **check(client, match, name, context, model, effort), "error": ""}
            except Exception as e:
                return {**key, "error": f"{type(e).__name__}: {str(e)[:200]}"}

        for future in as_completed([pool.submit(one, j) for j in jobs]):
            row = future.result()
            with lock:
                writer.writerow(row)
                f.flush()
                spent += row.get("cost") or 0
                count += 1
                if count % 250 == 0 or count == len(jobs):
                    print(f"  {count}/{len(jobs)}, ${spent:.2f}")
                if spent > budget:
                    print(f"Stopping: spent ${spent:.2f}. Re-run to carry on.")
                    pool.shutdown(cancel_futures=True)
                    break


COMPARE_RUNS = [  # (run label, model, reasoning effort, characters either side; None = the whole speech)
    ("gpt-6-luna, no reasoning", "openai/gpt-6-luna", "none", 300),
    ("gpt-6-luna, no reasoning, 100 characters", "openai/gpt-6-luna", "none", 100),
    ("gpt-6-luna, no reasoning, whole speech", "openai/gpt-6-luna", "none", None),
    ("gpt-6-luna", "openai/gpt-6-luna", None, 300),
    ("claude-haiku-5.5, no reasoning", "anthropic/claude-haiku-5.5", "none", 300),
    ("gemini-2.5-flash-lite", "google/gemini-2.5-flash-lite", None, 300),
    ("llama-4-scout", "meta-llama/llama-4-scout", None, 300),
    ("gpt-6.2-sol", "openai/gpt-6.2-sol", None, 300),
    ("claude-opus-5.5", "anthropic/claude-opus-5.5", None, 300),
]
FIELDS = ["run", "match_id", "model", "window", "reason", "is_place", "left_behind", "cost", "seconds",
          "input_tokens", "output_tokens", "error"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=os.environ.get("PP434_KEY", "jhellingsdata"))
    parser.add_argument("--url", default=GATEWAY)
    parser.add_argument("--only", choices=["all", "compare"])
    parser.add_argument("--n", type=int, help="only the first n matches (for a quick check)")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--budget", type=float, default=10)
    args = parser.parse_args()
    client = OpenAI(base_url=args.url, api_key=args.key, max_retries=4, timeout=180)

    matches, texts = find_matches()
    os.makedirs(DATA, exist_ok=True)
    matches.drop(columns=["start", "end"]).to_csv(MATCHES, index=False)
    print(f"{len(matches):,} matches in {matches['speech_id'].nunique():,} speeches; saved {MATCHES}")
    labelled = matches[matches["match_id"].isin(pd.read_csv(LABELS)["match_id"])]
    if args.n:
        matches, labelled = matches.head(args.n), labelled.head(args.n)

    if args.only in (None, "all"):
        jobs = [({"run": "gpt-6-luna, no reasoning", "match_id": m["match_id"], "model": "openai/gpt-6-luna",
                  "window": 300}, m["match"], m["name"], m["context"], "openai/gpt-6-luna", "none")
                for _, m in matches.iterrows()]
        run(client, jobs, CHECKS, FIELDS, args.workers, args.budget)

    if args.only in (None, "compare"):
        jobs = []
        for label, model, effort, chars in COMPARE_RUNS:
            for _, m in labelled.iterrows():
                context = window(texts[m["speech_id"]], m["start"], m["end"], chars)
                jobs.append(({"run": label, "match_id": m["match_id"], "model": model,
                              "window": chars or "speech"}, m["match"], m["name"], context, model, effort))
        run(client, jobs, COMPARE, FIELDS, args.workers, args.budget)

    # A summary against the hand labels
    if os.path.exists(COMPARE):
        labels = pd.read_csv(LABELS)
        answers = pd.read_csv(COMPARE).merge(labels, on="match_id", suffixes=("", "_true"))
        answers = answers[answers["error"].isna() | (answers["error"] == "")]
        answers["place_ok"] = answers["is_place"].astype(str) == answers["is_place_true"].astype(str)
        answers["lb_ok"] = answers["left_behind"].astype(str) == answers["left_behind_true"].astype(str)
        summary = answers.groupby("run").agg(n=("match_id", "size"), is_place=("place_ok", "mean"),
                                             left_behind=("lb_ok", "mean"), cost=("cost", "sum"))
        pd.set_option("display.width", 200)
        print(summary.round(3))


if __name__ == "__main__":
    main()
