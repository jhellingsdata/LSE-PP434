"""
Build the Week 10 Hansard datasets from TheyWorkForYou's scraped House of Commons debates.

    python download_hansard.py download   # fetch each sitting day's XML since 2015, gzipped (about 600 MB), plus MP lookups
    python download_hansard.py build      # parse everything into one compressed table, and make the small files for the repo
    python download_hansard.py places     # after editing the place rules: rebuild only place_names.csv and place_mentions.csv (no raw XML needed)
    python download_hansard.py archive    # optional: upload the raw XML (.tar) and the full table to S3 (HANSARD_S3_URI in .env)
    python download_hansard.py clean      # delete the raw XML, folder and .tar files (after build; after archive to keep a copy)

What ends up where
- data_raw/hansard_xml/*.xml.gz           raw XML cache: deleted by `clean` (not committed)
- data_raw/hansard_speeches_full.parquet  every speech, compressed (local or S3 only; not committed)
- S3 archive (optional, set HANSARD_S3_URI in .env): the three .tar files of raw XML, the full parquet, and parlparse/people.json and ministers-2010.json
- data/hansard/                           small files for the notebooks (committed):
    speeches_sample.parquet   Conservative and Labour speeches of 40+ words, up to 3,000 per party per year
    left_behind.parquet       every speech mentioning 'left behind' or 'levelling up', any party
    place_names.csv           the gazetteer: each council (LAD, 2025) and the names it is matched by
    place_mentions.csv        council x year x who was speaking: how many speeches mention it, and how many of those
                              also say 'left behind' or 'levelling up'

Sources
- Debates: TheyWorkForYou / ParlParse, https://www.theyworkforyou.com/pwdata/scrapedxml/debates/
  One file per sitting day; a day can be re-issued (2026-11-30a, 2026-11-30b, ...). We keep the last version.
- MPs, parties and seats: ParlParse people.json; government and opposition posts: ParlParse ministers-2010.json
  (https://github.com/mysociety/parlparse/tree/master/members)
- Council names: jhellingsdata/map-data, LAD_UK_2025_12.json
Hansard is Parliamentary copyright, reused under the Open Parliament Licence.
"""
import gzip, io, json, os, re, shutil, sys, tarfile, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd
import requests

BASE = "https://www.theyworkforyou.com/pwdata/scrapedxml/debates/"
MEMBERS = "https://raw.githubusercontent.com/mysociety/parlparse/master/members/"
LADS = "https://raw.githubusercontent.com/jhellingsdata/map-data/main/gbr/LAD_UK_2025_12.json"
START = "2015-01-01"
HERE = Path(__file__).parent
RAW = HERE / "data_raw" / "hansard_xml"
FULL = HERE / "data_raw" / "hansard_speeches_full.parquet"
OUT = HERE / "data" / "hansard"
HEADERS = {"User-Agent": "LSE PP434 teaching (Automated Data Visualisation for Policymaking)"}
GOVERNMENT = [("2015-01-01", "conservative"), ("2024-07-05", "labour")]     # governing party from each date
THEMES = r"\bleft[- ]behind\b|\blevell?ing[- ]up\b"                          # 'left behind' or 'levelling up'


# ---------------------------------------------------------------- download
def day_files():
    """The latest version of each sitting day's file from START onwards."""
    html = requests.get(BASE, headers=HEADERS, timeout=60).text
    latest = {}
    for name, day, letter in re.findall(r'href="(debates(\d{4}-\d{2}-\d{2})([a-z])\.xml)"', html):
        if day >= START and (day not in latest or letter > latest[day][1]):
            latest[day] = (name, letter)
    return sorted(v[0] for v in latest.values())


def fetch(name):
    path = RAW / (name + ".gz")
    if path.exists():
        return "cached"
    for attempt in range(4):
        try:
            r = requests.get(BASE + name, headers=HEADERS, timeout=120)
            r.raise_for_status()
            path.write_bytes(gzip.compress(r.content))      # about a quarter of the size
            return "ok"
        except Exception:
            time.sleep(5 * (attempt + 1))
    return "failed"


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    files = day_files()
    print(f"{len(files)} sitting days from {START}")
    with ThreadPoolExecutor(4) as pool:                      # four at a time: polite to TheyWorkForYou
        for i, status in enumerate(pool.map(fetch, files), 1):
            if i % 100 == 0 or status == "failed":
                print(i, status)
    for name in ["people.json", "ministers-2010.json"]:
        (RAW.parent / name).write_bytes(requests.get(MEMBERS + name, headers=HEADERS, timeout=120).content)
    (RAW.parent / "LAD_UK_2025_12.json").write_bytes(requests.get(LADS, headers=HEADERS, timeout=120).content)


# ---------------------------------------------------------------- MPs
def interval_lookup(rows):
    """[(person, start, end, value)] -> function(person, day) -> the value on that day, or None."""
    table = defaultdict(list)
    for person, start, end, value in rows:
        table[person].append((start or "0000", end or "9999", value))
    def find(person, day):
        for start, end, value in table.get(person, []):
            if start <= day <= end:
                return value
        return None
    return find


def member_lookups():
    people = json.loads((RAW.parent / "people.json").read_text())
    posts = {p["id"]: p for p in people["posts"]}
    parties = {o["id"]: o["name"] for o in people["organizations"]}
    commons = [m for m in people["memberships"]
               if posts.get(m.get("post_id"), {}).get("organization_id") == "house-of-commons"]
    party = interval_lookup([(m["person_id"], m.get("start_date"), m.get("end_date"), m.get("on_behalf_of_id")) for m in commons])
    seat = interval_lookup([(m["person_id"], m.get("start_date"), m.get("end_date"), posts[m["post_id"]]["area"]["name"])
                            for m in commons])
    ministers = json.loads((RAW.parent / "ministers-2010.json").read_text())["memberships"]
    def roles(source):
        return interval_lookup([(m["person_id"], m.get("start_date"), m.get("end_date"), m["role"])
                                for m in ministers if m.get("source") == source and "role" in m])
    return party, seat, roles("datadotparl/governmentpost"), roles("datadotparl/oppositionpost"), parties


def governing_party(day):
    current = None
    for start, p in GOVERNMENT:
        if day >= start:
            current = p
    return current


# ---------------------------------------------------------------- parse
def text_of(el):
    paras = [" ".join("".join(p.itertext()).split()) for p in el.iter("p")]
    return "\n".join(p for p in paras if p)


def parse_day(path):
    day = re.search(r"(\d{4}-\d{2}-\d{2})", path.name).group(1)
    root = ET.parse(io.BytesIO(gzip.decompress(path.read_bytes()))).getroot()
    major = minor = None
    for el in root:
        if el.tag == "major-heading":
            major, minor = " ".join("".join(el.itertext()).split()), None
        elif el.tag == "minor-heading":
            minor = " ".join("".join(el.itertext()).split())
        elif el.tag == "speech" and el.get("person_id"):
            yield {"speech_id": el.get("id").rsplit("/", 1)[-1], "date": day,
                   "person_id": el.get("person_id").rsplit("/", 1)[-1], "speaker": el.get("speakername"),
                   "debate": major, "subdebate": minor, "text": text_of(el)}


# ---------------------------------------------------------------- places
# Councils whose name is not how people say it, or is made of several places
ALIASES = {
    "Kingston upon Hull, City of": ["Hull", "Kingston upon Hull"], "Herefordshire, County of": ["Herefordshire"],
    "Bristol, City of": ["Bristol"], "City of Edinburgh": ["Edinburgh"], "Glasgow City": ["Glasgow"],
    "Dundee City": ["Dundee"], "Aberdeen City": ["Aberdeen"], "County Durham": ["County Durham", "Durham"],
    "Bournemouth, Christchurch and Poole": ["Bournemouth", "Christchurch", "Poole"],
    "Redcar and Cleveland": ["Redcar"], "Blackburn with Darwen": ["Blackburn"], "Telford and Wrekin": ["Telford"],
    "Bath and North East Somerset": ["Bath"], "Windsor and Maidenhead": ["Windsor", "Maidenhead"],
    "Brighton and Hove": ["Brighton", "Hove"], "Cheshire West and Chester": ["Cheshire West", "Chester"],
    "Westmorland and Furness": ["Westmorland", "Furness", "Barrow-in-Furness"], "Basingstoke and Deane": ["Basingstoke"],
    "Folkestone and Hythe": ["Folkestone"], "Tonbridge and Malling": ["Tonbridge"], "Hinckley and Bosworth": ["Hinckley"],
    "Oadby and Wigston": ["Oadby", "Wigston"], "King's Lynn and West Norfolk": ["King's Lynn"], "Newark and Sherwood": ["Newark"],
    "Epsom and Ewell": ["Epsom"], "Reigate and Banstead": ["Reigate"], "Nuneaton and Bedworth": ["Nuneaton", "Bedworth"],
    "Barking and Dagenham": ["Barking", "Dagenham"], "Hammersmith and Fulham": ["Hammersmith", "Fulham"],
    "Kensington and Chelsea": ["Kensington", "Chelsea"], "Derry City and Strabane": ["Derry", "Londonderry", "Strabane"],
    "Antrim and Newtownabbey": ["Newtownabbey"], "Fermanagh and Omagh": ["Fermanagh", "Omagh"],
    "Lisburn and Castlereagh": ["Lisburn"], "Armagh City, Banbridge and Craigavon": ["Armagh", "Craigavon"],
    "Newry, Mourne and Down": ["Newry"], "Dumfries and Galloway": ["Dumfries and Galloway"], "Argyll and Bute": ["Argyll"],
    "Perth and Kinross": ["Perth and Kinross"], "Na h-Eileanan Siar": ["Na h-Eileanan Siar", "Western Isles"],
    "Orkney Islands": ["Orkney"], "Shetland Islands": ["Shetland"], "Rhondda Cynon Taf": ["Rhondda Cynon Taf", "Rhondda"],
    "Merthyr Tydfil": ["Merthyr Tydfil", "Merthyr"], "Isle of Anglesey": ["Anglesey"], "Stoke-on-Trent": ["Stoke-on-Trent", "Stoke"],
    "Southend-on-Sea": ["Southend"], "Newcastle upon Tyne": ["Newcastle upon Tyne", "Newcastle"],
    "East Riding of Yorkshire": ["East Riding"],
}
# Towns often discussed on their own, and the council they are in
TOWNS = {
    "Grimsby": "North East Lincolnshire", "Cleethorpes": "North East Lincolnshire", "Scunthorpe": "North Lincolnshire",
    "Bishop Auckland": "County Durham", "Workington": "Cumberland", "Whitehaven": "Cumberland", "Carlisle": "Cumberland",
    "Blyth": "Northumberland", "Ashington": "Northumberland", "Clacton": "Tendring", "Jaywick": "Tendring",
    "Margate": "Thanet", "Ramsgate": "Thanet", "Skegness": "East Lindsey", "Grantham": "South Kesteven",
    "Stockton": "Stockton-on-Tees", "Huddersfield": "Kirklees", "Dewsbury": "Kirklees", "Batley": "Kirklees",
    "Halifax": "Calderdale", "Lowestoft": "East Suffolk", "Torquay": "Torbay", "Penzance": "Cornwall", "Truro": "Cornwall",
    "Llanelli": "Carmarthenshire", "Port Talbot": "Neath Port Talbot", "Ebbw Vale": "Blaenau Gwent",
    "Barrow": "Westmorland and Furness", "Kendal": "Westmorland and Furness", "Morecambe": "Lancaster",
    "Accrington": "Hyndburn", "Ashfield": "Ashfield", "Worksop": "Bassetlaw", "Redditch": "Redditch",
}
# Council names that are mostly something else in Parliament: a surname, a sport, Parliament itself, a first name
DROP = {"Hart", "Rugby", "Westminster", "Angus", "Highland"}


def gazetteer():
    path = RAW.parent / "LAD_UK_2025_12.json"
    if not path.exists():
        path.write_bytes(requests.get(LADS, headers=HEADERS, timeout=120).content)
    lads = json.loads(path.read_text())
    geoms = list(lads["objects"].values())[0]["geometries"]
    rows = []
    for g in geoms:
        geo_id, name = g["properties"]["id"], g["properties"]["name"]
        for alias in ALIASES.get(name, [name]):
            if alias not in DROP:
                rows.append({"geo_id": geo_id, "name": name, "match": alias})
    gaz = pd.DataFrame(rows)
    ids = gaz.drop_duplicates("name").set_index("name")["geo_id"]
    towns = pd.DataFrame([{"geo_id": ids[lad], "name": lad, "match": town} for town, lad in TOWNS.items() if lad in ids])
    return pd.concat([gaz, towns]).drop_duplicates("match").sort_values(["geo_id", "match"])


def place_pattern(names):
    """One regex for all names, longest first (so 'Newcastle-under-Lyme' wins over 'Newcastle').
    'Reading' after First/Second/Third is a stage of a bill, 'York' after 'New' or in 'Duke of York' is not York,
    Oxford, Cambridge and Derby are often a university, a vaccine, a scandal or a football club,
    and a few council names are also an MP's surname (James Sunderland, Alexander Stafford)."""
    parts = []
    for n in sorted(set(names), key=len, reverse=True):
        p = re.escape(n)
        if n == "Reading":
            p = r"(?<!First )(?<!Second )(?<!Third )(?<!first )(?<!second )(?<!third )" + p
        if n == "York":
            p = r"(?<!New )(?<!Elizabeth of )(?<!Duke of )(?<!Duchess of )(?<!Archbishop of )" + p
        if n in ("Lancaster", "Cornwall"):
            p = r"(?<!Duchy of )(?<!Duke of )" + p            # the Chancellor of the Duchy of Lancaster is a minister
        if n in ("Oxford", "Cambridge"):                       # 'Oxford University', 'Oxford-AstraZeneca', 'Oxford-Cambridge arc', 'Cambridge Analytica'
            p = r"(?<!University of )(?<![-–])" + p + r"(?![-–]| University| Dictionary| Analytica| Building Society| Union| Brookes| Street| Circus)"
        if n == "Rother":
            p = p + r"(?! Valley)"                              # Rother Valley is a seat in Rotherham; Rother is in East Sussex
        if n == "Sutton":
            p = r"(?<!Jim )" + p + r"(?! Trust| Coldfield| Hoo)"    # the Sutton Trust, Sutton Coldfield (Birmingham)
        if n == "Sunderland":
            p = r"(?<!James )" + p                              # James Sunderland is an MP
        if n == "Stafford":
            p = r"(?<!Alexander )" + p                          # Alexander Stafford is an MP
        if n == "Derby":
            p = r"(?<!West )" + p + r"(?! County| Day)"         # West Derby is a Liverpool seat; Derby County is a football club
        parts.append(p)
    return re.compile(r"\b(" + "|".join(parts) + r")\b")


# MPs are named by their seat: 'the hon. Member for Liverpool, West Derby (Ian Byrne)'. Those are people, not places, so we remove them first.
SEAT = r"[A-Z][\w'’-]*(?:,? (?:and |upon |on |with |of |the |in )?[A-Z][\w'’-]*){0,4}"     # a run of capitalised words: 'Hornsey and Wood Green'
NAME = r" \((?:[A-Z][\w.'’-]*\.? ?){2,5}\)"                                                  # the MP's name in brackets: ' (Jill Mortimer)'
MEMBER_FOR = re.compile(r"(?:Member|MP)s? for " + SEAT + "(?:" + NAME + ")?")                  # 'the hon. Member for North West Durham was right'
MEMBER_LIST = re.compile(r"(?:,|\band) for " + SEAT + NAME)                                     # 'the Members for Bury South (...), for Rutland and Melton (...)'


def strip_members(text):
    return MEMBER_LIST.sub(" ", MEMBER_FOR.sub(" ", text))


# ---------------------------------------------------------------- build
def speaker_group(row):
    if pd.isna(row["party_id"]) or row["party_id"] in ("speaker", "deputy-speaker"):
        return None
    if pd.notna(row["minister_role"]):
        return "Minister"
    if row["in_government"]:
        return "Government backbencher"
    if pd.notna(row["shadow_role"]):
        return "Opposition frontbencher"
    return "Opposition backbencher"


def enrich(df, lookups):
    party, seat, gov_role, opp_role, parties = lookups
    pid = "uk.org.publicwhip/person/" + df["person_id"]
    df["party_id"] = [party(p, d) for p, d in zip(pid, df["date"])]
    df["party_id"] = df["party_id"].replace({"labourco-operative": "labour"})   # Labour/Co-operative MPs sit as Labour
    df["party"] = df["party_id"].map(parties).fillna(df["party_id"])
    df["constituency"] = [seat(p, d) for p, d in zip(pid, df["date"])]
    df["minister_role"] = [gov_role(p, d) for p, d in zip(pid, df["date"])]
    df["shadow_role"] = [opp_role(p, d) for p, d in zip(pid, df["date"])]
    df["governing_party"] = df["date"].map(governing_party)
    df["in_government"] = df["party_id"] == df["governing_party"]
    df["speaker_group"] = df.apply(speaker_group, axis=1)
    df["words"] = df["text"].str.split().str.len()
    df["date"] = pd.to_datetime(df["date"])
    return df


def mention_counts(df, year, pattern, to_geo):
    """For one year of speeches: each council, and who was speaking, with the speeches that mention it and how many of those
    also say 'left behind' or 'levelling up'."""
    lb = df["text"].str.contains(THEMES, case=False, regex=True)
    found = [(sid, to_geo[m], grp, flag) for sid, text, grp, flag in zip(df["speech_id"], df["text"], df["speaker_group"], lb)
             for m in set(pattern.findall(strip_members(text)))]
    f = pd.DataFrame(found, columns=["speech_id", "geo_id", "speaker_group", "left_behind"]).drop_duplicates(["speech_id", "geo_id"])
    c = f.groupby(["geo_id", "speaker_group"]).agg(speeches=("speech_id", "count"), left_behind=("left_behind", "sum")).reset_index()
    c.insert(1, "year", int(year))
    return c


def places():
    """Rebuild only place_names.csv and place_mentions.csv, from the full parquet that `build` wrote. Use this after changing
    ALIASES, TOWNS, DROP or the matching rules: it needs no raw XML and leaves the speech files alone."""
    import pyarrow.parquet as pq
    gaz = gazetteer()
    gaz.to_csv(OUT / "place_names.csv", index=False)
    pattern, to_geo = place_pattern(gaz["match"]), dict(zip(gaz["match"], gaz["geo_id"]))
    full = pq.read_table(FULL, columns=["speech_id", "date", "speaker_group", "text"]).to_pandas()
    counts = []
    for year, df in full.groupby(full["date"].dt.year):
        counts.append(mention_counts(df, year, pattern, to_geo))
        print(f"{year}: {len(df):,} speeches")
    counts = pd.concat(counts).merge(gaz.drop_duplicates("geo_id")[["geo_id", "name"]], on="geo_id")
    counts.to_csv(OUT / "place_mentions.csv", index=False)
    print(f"place_names.csv: {len(gaz)} names; place_mentions.csv: {len(counts):,} rows")


def build():
    """One year at a time, so the whole corpus never has to fit in memory."""
    import pyarrow as pa, pyarrow.parquet as pq
    OUT.mkdir(parents=True, exist_ok=True)
    lookups = member_lookups()
    gaz = gazetteer()
    gaz.to_csv(OUT / "place_names.csv", index=False)
    pattern, to_geo = place_pattern(gaz["match"]), dict(zip(gaz["match"], gaz["geo_id"]))
    cols = ["speech_id", "date", "person_id", "speaker", "party", "constituency", "speaker_group",
            "minister_role", "shadow_role", "in_government", "debate", "subdebate", "words", "text"]
    writer, samples, themed, counts, total = None, [], [], [], 0
    files = sorted(RAW.glob("*.xml.gz"))
    years = sorted({re.search(r"(\d{4})-", f.name).group(1) for f in files})
    for year in years:
        rows = [r for f in files if f.name.startswith(f"debates{year}-") for r in parse_day(f)]
        df = enrich(pd.DataFrame(rows), lookups)
        del rows
        table = pa.Table.from_pandas(df, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(FULL, table.schema, compression="zstd")
        writer.write_table(table.cast(writer.schema))
        total += len(df)

        # 1. Sample for the classifier: Conservative and Labour, 40+ words, up to 3,000 per party in the year
        main = df[df["party_id"].isin(["conservative", "labour"]) & (df["words"] >= 40)]
        samples.append(main.sample(frac=1, random_state=434).groupby("party").head(3000)[cols])
        # 2. Every speech mentioning 'left behind' or 'levelling up'
        lb = df["text"].str.contains(THEMES, case=False, regex=True)
        themed.append(df.loc[lb, cols])
        # 3. Council mentions ('the hon. Member for X' removed first)
        counts.append(mention_counts(df, year, pattern, to_geo))
        print(f"{year}: {len(df):,} speeches")
    writer.close()
    print(f"{total:,} speeches: {FULL.stat().st_size / 1e6:.0f} MB")

    pd.concat(samples).sort_values("date").to_parquet(OUT / "speeches_sample.parquet", index=False, compression="zstd")
    pd.concat(themed).to_parquet(OUT / "left_behind.parquet", index=False, compression="zstd")
    counts = pd.concat(counts).merge(gaz.drop_duplicates("geo_id")[["geo_id", "name"]], on="geo_id")
    counts.to_csv(OUT / "place_mentions.csv", index=False)
    for f in sorted(OUT.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e6:.1f} MB")


# ---------------------------------------------------------------- tidy up
def env(key):
    """Read one value from the repo's .env without printing anything."""
    for line in (HERE.parents[1] / ".env").read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')
    return os.environ.get(key)


def archive():
    """Upload the raw XML (as .tar files: they are already gzipped inside), the full table and the ParlParse
    snapshots (people.json, ministers-2010.json) to S3. The last two go in a parlparse/ subfolder."""
    import boto3
    uri = env("HANSARD_S3_URI")                               # e.g. s3://your-bucket/your-folder/
    if not uri:
        sys.exit("Add HANSARD_S3_URI=s3://bucket/prefix/ to .env first")
    bucket, prefix = uri[5:].split("/", 1)
    if RAW.exists():
        with tarfile.open(RAW.parent / "hansard_xml.tar", "w") as t:
            t.add(RAW, arcname="hansard_xml")
    s3 = boto3.client("s3", aws_access_key_id=env("AWS_ACCESS_KEY_ID"),
                      aws_secret_access_key=env("AWS_SECRET_ACCESS_KEY"), region_name=env("AWS_DEFAULT_REGION"))
    parlparse = [RAW.parent / "people.json", RAW.parent / "ministers-2010.json"]
    for f in sorted(RAW.parent.glob("hansard_xml*.tar")) + [FULL] + parlparse:
        if f.exists():
            folder = "parlparse/" if f in parlparse else ""
            s3.upload_file(str(f), bucket, prefix.rstrip("/") + "/" + folder + f.name)
            print(f"uploaded {folder}{f.name} ({f.stat().st_size / 1e6:.0f} MB)")


def clean():
    """Delete the raw XML (the folder and any .tar files). Archive first if you want to keep a copy."""
    if not FULL.exists():
        sys.exit("Run build first: the raw XML is the only copy until then")
    targets = ([RAW] if RAW.exists() else []) + sorted(RAW.parent.glob("hansard_xml*.tar"))
    size = sum(f.stat().st_size for t in targets for f in ([t] if t.is_file() else t.glob("*"))) / 1e6
    for t in targets:
        shutil.rmtree(t) if t.is_dir() else t.unlink()
    print(f"deleted the raw XML ({size:.0f} MB)")


if __name__ == "__main__":
    {"download": download, "build": build, "places": places, "archive": archive, "clean": clean}[sys.argv[1]]()
