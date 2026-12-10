"""
Week 11, DS11_5 and DS11_6: download UK Parliament petitions, and make embeddings with an API model.

    python weeks/week11/build_embeddings.py                    # everything (about $0.50, 15-20 minutes)
    python weeks/week11/build_embeddings.py petitions          # just download the petitions (no cost)
    python weeks/week11/build_embeddings.py embed-petitions    # embed the downloaded petitions
    python weeks/week11/build_embeddings.py embed-hansard      # embed the Week 10 Hansard speeches

Safe to re-run: each step skips files that already exist (delete a file to remake it).

Writes to weeks/week11/data/:
    petitions.csv                       every petition on petition.parliament.uk (the 2024- Parliament)
    petitions_te3small.npy              text-embedding-3-small, 512 numbers per petition (float16)
    petitions_qwen3.npy                 qwen3-embedding-8b, 512 numbers per petition (float16)
    left_behind_te3small.npy            text-embedding-3-small for Week 10's left_behind.parquet, in the same order
    hansard_sample_12k.csv / _te3small.npy   DS10_12's classifier sample (500 per party per year), embedded
"""
import argparse
import os
import re
import sys
import time
import urllib.request
import json

import numpy as np
import pandas as pd
from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
HANSARD = os.path.join(HERE, "..", "week10", "data", "hansard")
DATA = os.path.join(HERE, "data")
GATEWAY = "https://4lchopwfjb5lyf2uilp3hmkb6a0ypaqg.lambda-url.eu-west-2.on.aws/v1"
DIMENSIONS = 512                     # text-embedding-3 and qwen3 can shorten their vectors; 512 keeps files small
MAX_CHARS = 20_000                   # about 5,000 tokens: under the 8,192-token limit of text-embedding-3
MODELS = {"te3small": "openai/text-embedding-3-small", "qwen3": "qwen/qwen3-embedding-8b"}


def path(name):
    return os.path.join(DATA, name)


# ---------------------------------------------------------------- petitions
def get(url, tries=4):
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "LSE PP434 course (teaching)"})
            return json.loads(urllib.request.urlopen(request, timeout=60).read())
        except Exception as e:
            if attempt == tries - 1:
                raise
            print(f"  retrying {url}: {e}")
            time.sleep(5 * (attempt + 1))


def download_petitions():
    out = path("petitions.csv")
    if os.path.exists(out):
        print(f"{out} exists; skipping the download")
        return
    rows, page = [], 1
    while True:
        data = get(f"https://petition.parliament.uk/petitions.json?state=all&page={page}")
        for p in data["data"]:
            a = p["attributes"]
            rejection = a.get("rejection") or {}
            details = rejection.get("details") or ""
            rows.append({
                "id": p["id"],
                "state": a["state"],
                "action": a["action"],
                "background": a.get("background") or "",
                "additional_details": a.get("additional_details") or "",
                "signatures": a.get("signature_count") or 0,
                "created": (a.get("created_at") or "")[:10],
                "opened": (a.get("opened_at") or "")[:10],
                "department": "; ".join(d["name"] for d in a.get("departments") or []),
                "rejection": rejection.get("code") or "",
                # A duplicate's rejection message links to the petition(s) it repeats
                "duplicate_of": " ".join(re.findall(r"petitions/(\d+)", details)) if rejection.get("code") == "duplicate" else "",
                "response": (a.get("government_response") or {}).get("summary") or "",
                "debated": bool(a.get("debate")),
            })
        if page % 50 == 0:
            print(f"  page {page}: {len(rows):,} petitions")
        if not data["links"].get("next"):
            break
        page += 1
        time.sleep(0.3)                                    # be polite to Parliament's server
    petitions = pd.DataFrame(rows)
    os.makedirs(DATA, exist_ok=True)
    petitions.to_csv(out, index=False)
    print(f"Saved {len(petitions):,} petitions to {out}")
    print(petitions["state"].value_counts().to_string())


def petition_text(p):
    return (p["action"].strip() + "\n" + p["background"].strip()).strip()


# ---------------------------------------------------------------- embeddings
def batches(texts, max_texts=100, max_chars=300_000):
    """Groups of texts small enough for one request: at most 100 texts, and about 75,000 tokens."""
    group, size = [], 0
    for t in texts:
        t = t[:MAX_CHARS] or " "
        if group and (len(group) == max_texts or size + len(t) > max_chars):
            yield group
            group, size = [], 0
        group.append(t)
        size += len(t)
    if group:
        yield group


def embed(client, texts, model):
    """Embed a list of texts. Returns a float16 array, one row per text, each row of length 1."""
    vectors, spent, start = [], 0.0, time.time()
    for n, chunk in enumerate(batches(texts)):
        for attempt in range(4):
            try:
                raw = client.embeddings.with_raw_response.create(model=model, input=chunk, dimensions=DIMENSIONS)
                break
            except Exception as e:
                if attempt == 3:
                    raise
                print(f"  retrying batch {n}: {str(e)[:150]}")
                time.sleep(5 * (attempt + 1))
        response = raw.parse()
        spent += float(raw.headers.get("x-request-cost") or 0)
        vectors.extend(d.embedding for d in sorted(response.data, key=lambda d: d.index))
        if n % 20 == 0:
            print(f"  {model}: {len(vectors):,}/{len(texts):,} ({time.time() - start:.0f}s)")
    v = np.array(vectors, dtype=np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)          # length 1, so similarity is a dot product
    print(f"  {model}: {len(texts):,} texts in {time.time() - start:.0f}s (gateway cost about ${spent:.3f})")
    return v.astype(np.float16)


def embed_petitions(client):
    petitions = pd.read_csv(path("petitions.csv"), keep_default_na=False)
    texts = [petition_text(p) for _, p in petitions.iterrows()]
    for short, model in MODELS.items():
        out = path(f"petitions_{short}.npy")
        if os.path.exists(out):
            print(f"{out} exists; skipping")
            continue
        np.save(out, embed(client, texts, model))
        print(f"Saved {out}")


def embed_hansard(client):
    out = path("left_behind_te3small.npy")
    if not os.path.exists(out):
        speeches = pd.read_parquet(os.path.join(HANSARD, "left_behind.parquet")).reset_index(drop=True)
        np.save(out, embed(client, speeches["text"].tolist(), MODELS["te3small"]))
        print(f"Saved {out}")
    out = path("hansard_sample_12k_te3small.npy")
    if not os.path.exists(out):
        sample = pd.read_parquet(os.path.join(HANSARD, "speeches_sample.parquet"))
        sample = sample.groupby([sample["date"].dt.year, "party"]).sample(500, random_state=434).reset_index(drop=True)
        keep = sample[["speech_id", "date", "party", "speaker_group", "in_government", "words"]].copy()
        keep["date"] = keep["date"].dt.strftime("%Y-%m-%d")
        keep.to_csv(path("hansard_sample_12k.csv"), index=False)
        np.save(out, embed(client, sample["text"].tolist(), MODELS["te3small"]))
        print(f"Saved {out} and hansard_sample_12k.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=["petitions", "embed-petitions", "embed-hansard"])
    parser.add_argument("--key", default=os.environ.get("PP434_KEY", "jhellingsdata"))
    parser.add_argument("--url", default=GATEWAY)
    args = parser.parse_args()
    client = OpenAI(base_url=args.url, api_key=args.key, max_retries=4, timeout=300)
    os.makedirs(DATA, exist_ok=True)
    if args.step in (None, "petitions"):
        download_petitions()
    if args.step in (None, "embed-petitions"):
        embed_petitions(client)
    if args.step in (None, "embed-hansard"):
        embed_hansard(client)


if __name__ == "__main__":
    main()
