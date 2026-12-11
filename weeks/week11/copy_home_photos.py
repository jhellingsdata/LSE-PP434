"""
Week 11, DS11_7: keep a copy of the 120 home photos in this repository, so a class running the notebook at the same
time doesn't overload Wikimedia (which answers 'too many requests' after a few downloads from one address).

    python weeks/week11/copy_home_photos.py

Downloads each photo's 500-pixel copy from Wikimedia Commons once, politely (one a minute, waiting five minutes
whenever Wikimedia says 'too many requests'): about two hours, into data/home_photos/<photo_id>.jpg. Then data/home_photos.csv gets:
  image      the link to our copy on GitHub (what DS11_7 and compare_images.py download)
  wikimedia  the link to Wikimedia's 500-pixel copy (where it came from)
The photos are openly licensed (CC0, CC BY, CC BY-SA or public domain); each one's author, licence and Commons page
stay in home_photos.csv. Safe to re-run: photos already copied are skipped.
"""
import time
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).parent
TABLE = HERE / "data" / "home_photos.csv"
FOLDER = HERE / "data" / "home_photos"
GITHUB = "https://raw.githubusercontent.com/jhellingsdata/LSE-PP434/main/weeks/week11/data/home_photos/"
HEADERS = {"User-Agent": "LSE PP434 course (teaching; github.com/jhellingsdata/LSE-PP434)"}   # Wikimedia asks for one
PAUSE = 60                                                                                      # seconds between photos

FOLDER.mkdir(exist_ok=True)
photos = pd.read_csv(TABLE)
if "wikimedia" not in photos:                         # first run: the image column still holds Wikimedia's links
    photos.insert(photos.columns.get_loc("image") + 1, "wikimedia", photos["image"])


def fetch(url):
    """One download. If Wikimedia says we're asking too often (429), wait five minutes and try again (up to 12
    times): its own Retry-After of 10 seconds turned out to be far too short."""
    for attempt in range(12):
        reply = requests.get(url, headers=HEADERS, timeout=60)
        if reply.status_code != 429:
            return reply
        print(f"  {time.strftime('%H:%M')} Wikimedia says too many requests; waiting 5 minutes", flush=True)
        time.sleep(300)
    return reply


for p in photos.itertuples():
    path = FOLDER / f"{p.photo_id}.jpg"
    if path.exists():
        continue
    reply = fetch(p.wikimedia)
    if reply.status_code == 404:                      # a photo narrower than 500 pixels has no 500px copy
        time.sleep(PAUSE)
        reply = fetch(p.original)
    reply.raise_for_status()
    assert reply.content[:3] == b"\xff\xd8\xff", f"photo {p.photo_id} isn't a JPEG"
    path.write_bytes(reply.content)
    print(f"{time.strftime('%H:%M')} photo {p.photo_id} copied", flush=True)
    time.sleep(PAUSE)

photos["image"] = [GITHUB + f"{i}.jpg" for i in photos["photo_id"]]
photos.to_csv(TABLE, index=False)
sizes = [f.stat().st_size for f in FOLDER.glob("*.jpg")]
print(f"{len(sizes)} photos in {FOLDER} ({sum(sizes) / 1e6:.1f} MB); home_photos.csv now points to the copies")
