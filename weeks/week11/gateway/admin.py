"""
Admin for the PP434 LLM gateway. Run from your own computer, in the repo, with the course .env:

    python weeks/week11/gateway/admin.py schema                  # tables, models, students, requests (changes nothing)
    python weeks/week11/gateway/admin.py migrate                 # once: add the `provider` columns (safe to re-run)
    python weeks/week11/gateway/admin.py openai-prices           # load OpenAI's own prices from openai_prices.csv
    python weeks/week11/gateway/admin.py models                  # check ALLOWLIST against OpenRouter's names and prices
    python weeks/week11/gateway/admin.py models --suggest        # newest models from each main provider
    python weeks/week11/gateway/admin.py models --search luna    # find models by name
    python weeks/week11/gateway/admin.py models --sync           # copy every OpenRouter model and price into the table (off)
    python weeks/week11/gateway/admin.py models --apply          # switch on ALLOWLIST, switch off everything else
                                                    (add --openai-direct if the gateway sends OpenAI names to OpenAI)
    python weeks/week11/gateway/admin.py student jhellingsdata --name "Josh Hellings" --max 5 --cohort "Capstone 2026-27"
    python weeks/week11/gateway/admin.py students students-2026.csv --dry-run   # preview, then run without --dry-run
        (the course sheet as CSV: Name1, Name2, GitHub account; or a simple CSV: github, name, [max_cost], [cohort].
         Cohort defaults to "PP434 <this academic year>", e.g. "PP434 2026-27")
    python weeks/week11/gateway/admin.py usage [--cohort "PP434 2026-27"]       # spend per student
    python weeks/week11/gateway/admin.py balance                 # credit left on the OpenRouter key vs unspent budgets
    python weeks/week11/gateway/admin.py connections             # the database's connection limit, and what's open now

Two kinds of model in the `models` table (column `provider`):
    openai      OpenAI's own names (gpt-4o-mini) with OpenAI's list prices. 2025 student code uses these.
    openrouter  OpenRouter's names (anthropic/claude-haiku-4.5) with OpenRouter's prices.

Reads AWS_RDS_HOST, AWS_RDS_PORT, AWS_RDS_DBNAME, AWS_RDS_USER, AWS_RDS_PASSWORD and OPENROUTER_API_KEY from .env.
"""
import argparse
import csv
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

import pymysql
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))

# Models students may use. Names without a "/" are OpenAI's own (so 2025 code keeps working); the rest are OpenRouter's.
# Check with `models`, then switch on with `models --apply`.
ALLOWLIST = {
    "text": [
        # OpenAI's own names: those used in 2025, plus OpenAI's current cheap models (prices: openai_prices.csv)
        "gpt-4o-mini", "gpt-4.1-mini", "gpt-4.1-nano", "gpt-5", "gpt-5-mini", "gpt-5-nano", "gpt-5.1",
        "gpt-6-luna", "gpt-5.6-luna", "gpt-5.4-mini",
        # OpenRouter's names: a cheap, current model from each main company, for comparing models
        "openai/gpt-6-luna", "openai/gpt-5.4-mini", "openai/gpt-5-mini", "openai/gpt-5-nano", "openai/gpt-4o-mini",
        "openai/gpt-oss-120b",
        "anthropic/claude-haiku-5.5", "anthropic/claude-haiku-4.5",
        "google/gemini-3.8-flash", "google/gemini-2.5-flash-lite",
        "meta-llama/llama-4-scout", "meta-llama/llama-4-maverick",
        "mistralai/mistral-small-2603",
        "deepseek/deepseek-v4.1-flash",
        "qwen/qwen4-35b-a3b",
        "x-ai/grok-4.3",
        # Flagships, for tests like DS11_2's comparison: on, but for staff only (see STAFF_ONLY)
        "openai/gpt-6.2-sol", "openai/gpt-6.2-astra", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5",
    ],
    "embedding": [
        "text-embedding-3-small",
        "openai/text-embedding-3-small", "openai/text-embedding-3-large",
        "qwen/qwen3-embedding-8b", "amazon/titan-embed-text-v2",
    ],
}
# Models in ALLOWLIST that only staff may use: anyone whose cohort starts with "Staff", e.g. "Staff 2026-27".
# Students don't see them in GET /models, and get the usual "not available" error if they ask for one.
STAFF_ONLY = ["openai/gpt-6.2-sol", "openai/gpt-6.2-astra", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5"]
PROVIDERS = ["openai", "anthropic", "google", "meta-llama", "mistralai", "deepseek", "qwen", "x-ai", "amazon"]
# Cohort for students added in earlier years who never made a request (must not contain this year, e.g. "2026-27")
UNUSED = "unused, added before 2026"


def connect():
    return pymysql.connect(host=os.environ["AWS_RDS_HOST"], port=int(os.environ.get("AWS_RDS_PORT", 3306)),
                           user=os.environ["AWS_RDS_USER"], password=os.environ["AWS_RDS_PASSWORD"],
                           database=os.environ["AWS_RDS_DBNAME"], connect_timeout=10, autocommit=True,
                           cursorclass=pymysql.cursors.DictCursor)


def openrouter(path):
    request = urllib.request.Request("https://openrouter.ai/api/v1" + path,
                                     headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())["data"]


def openrouter_models():
    """OpenRouter's models, keyed by id, with type 'text' or 'embedding' and prices per million tokens.
    Variants such as ':free', ':batch' and ':tee' are left out."""
    models = {}
    for m in openrouter("/models"):
        models[m["id"]] = m | {"type": "text"}
    try:
        for m in openrouter("/embeddings/models"):
            models[m["id"]] = m | {"type": "embedding"}
    except Exception as e:
        print(f"(Couldn't list embedding models separately: {e}. Checking the main list instead.)")
        for m in models.values():
            if "embeddings" in (m.get("architecture") or {}).get("output_modalities", []):
                m["type"] = "embedding"
    for m in models.values():
        price = m.get("pricing") or {}
        per_million = lambda key: float(price.get(key) or 0) * 1_000_000
        m["input"], m["output"], m["cached"] = per_million("prompt"), per_million("completion"), per_million("input_cache_read")
        m["inputs"] = ",".join(sorted((m.get("architecture") or {}).get("input_modalities", ["text"])))
        m["per_image"] = float(price.get("image") or 0)            # a flat fee per image read, for some models
    return {k: v for k, v in models.items() if ":" not in k}


def show(m):
    created = datetime.fromtimestamp(m["created"], timezone.utc).strftime("%Y-%m") if m.get("created") else "       "
    per_image = f"  + ${m['per_image']:.4f}/image" if m.get("per_image") else ""
    return (f"{m['id']:<42} {m['type']:<9} in ${m['input']:>6.3f}  out ${m['output']:>6.3f} per M  "
            f"context {m.get('context_length') or 0:>9,}  {created}  inputs: {m['inputs']}{per_image}")


def columns(cur, table):
    cur.execute(f"SHOW COLUMNS FROM `{table}`")
    return {row["Field"] for row in cur.fetchall()}


def cmd_schema(args):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SHOW TABLES")
        for row in cur.fetchall():
            table = list(row.values())[0]
            cur.execute(f"SHOW CREATE TABLE `{table}`")
            print(cur.fetchone()["Create Table"])
            cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
            print(f"-- {cur.fetchone()['n']} rows\n")
        provider = "provider" if "provider" in columns(cur, "models") else "'-' AS provider"
        cur.execute(f"SELECT model_name, model_type, {provider}, is_active, input_cost_per_million, output_cost_per_million "
                    "FROM models WHERE is_active = TRUE ORDER BY model_name")
        print("Models switched on:")
        for m in cur.fetchall():
            print(f"  {m['model_name']:<42} {m['model_type']:<9} {m['provider']:<10} "
                  f"in ${m['input_cost_per_million']} out ${m['output_cost_per_million']}")
        cur.execute("SELECT COUNT(*) AS models_off FROM models WHERE NOT is_active")
        print(cur.fetchone())
        cur.execute("SELECT COUNT(*) AS students, ROUND(SUM(max_cost), 2) AS budget FROM students")
        print("Students:", cur.fetchone())
        cur.execute("SELECT model_name, COUNT(*) AS requests, ROUND(SUM(cost), 4) AS cost FROM requests GROUP BY model_name")
        print("Requests so far:", cur.fetchall())


def cmd_migrate(args):
    """Add `provider` to models (who sets the price and name) and to requests (who served it). Safe to re-run."""
    with connect() as conn, conn.cursor() as cur:
        if "provider" not in columns(cur, "models"):
            cur.execute("ALTER TABLE models ADD COLUMN provider VARCHAR(20) NOT NULL DEFAULT 'openrouter' AFTER model_type")
            print("models: added provider")
        cur.execute("UPDATE models SET provider = 'openai' WHERE model_name NOT LIKE '%%/%%'")
        print(f"models: {cur.rowcount} OpenAI-named models marked provider = 'openai'")
        if "provider" not in columns(cur, "requests"):
            cur.execute("ALTER TABLE requests ADD COLUMN provider VARCHAR(20) NULL AFTER model_name")
            print("requests: added provider")
        cur.execute("UPDATE requests SET provider = 'openai' WHERE provider IS NULL")
        print(f"requests: {cur.rowcount} earlier requests marked provider = 'openai' (2025 went to OpenAI directly)")
        # Students: a cohort for each (PP434 and the year, or another group such as a Capstone project)
        if "cohort" not in columns(cur, "students"):
            cur.execute("ALTER TABLE students ADD COLUMN cohort VARCHAR(50) NULL")
            print("students: added cohort")
        cur.execute("""SELECT s.student_id, MIN(r.timestamp) AS first_used FROM students s
                       LEFT JOIN requests r ON r.student_id = s.student_id WHERE s.cohort IS NULL GROUP BY s.student_id""")
        for row in cur.fetchall():                               # earlier students: the year they first used it
            label = academic_year(row["first_used"]) if row["first_used"] else UNUSED
            cur.execute("UPDATE students SET cohort = %s WHERE student_id = %s", (label, row["student_id"]))
        # An earlier version labelled these "before 2026-27", which `balance` then counted as this year's
        cur.execute("UPDATE students SET cohort = %s WHERE cohort = 'before 2026-27'", (UNUSED,))
        if cur.rowcount:
            print(f"students: {cur.rowcount} relabelled '{UNUSED}'")
        # 2025 typed every OpenAI model as text: mark the image and audio models as what they are
        cur.execute("UPDATE models SET model_type = 'image' WHERE model_name LIKE 'gpt-image%%' AND model_type <> 'image'")
        fixed = cur.rowcount
        cur.execute("UPDATE models SET model_type = 'audio' WHERE (model_name LIKE '%%audio%%' OR model_name LIKE '%%realtime%%') "
                    "AND model_name NOT LIKE '%%/%%' AND model_type <> 'audio'")
        if fixed + cur.rowcount:
            print(f"models: {fixed} image and {cur.rowcount} audio models given the right model_type")
        # Images: which models read them, and what images cost where that differs from text
        have = columns(cur, "models")
        for column, definition in [("input_modalities", "VARCHAR(100) NULL"),            # e.g. text,image,file
                                   ("image_input_cost_per_million", "FLOAT NULL"),       # image tokens, if priced apart
                                   ("image_cost_per_image", "FLOAT NULL")]:              # flat fee per image read
            if column not in have:
                cur.execute(f"ALTER TABLE models ADD COLUMN {column} {definition}")
                print(f"models: added {column}")
        if "staff_only" not in have:                             # e.g. pricey flagships, for staff tests only
            cur.execute("ALTER TABLE models ADD COLUMN staff_only BOOLEAN NOT NULL DEFAULT FALSE")
            print("models: added staff_only (set it with `models --apply`, from STAFF_ONLY)")


def upsert(cur, name, kind, provider, input_price, cached, output_price, active):
    cur.execute("""INSERT INTO models (model_name, model_type, provider, input_cost_per_million, cached_input_cost_per_million,
                                       output_cost_per_million, is_active)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE model_type = VALUES(model_type), provider = VALUES(provider),
                       input_cost_per_million = VALUES(input_cost_per_million),
                       cached_input_cost_per_million = VALUES(cached_input_cost_per_million),
                       output_cost_per_million = VALUES(output_cost_per_million)""",
                (name, kind, provider, input_price, cached, output_price, active))


def set_images(cur, name, modalities=None, image_input=None, per_image=None):
    """Fill the image columns (added by `migrate`) for one model. Does nothing before `migrate`."""
    global _image_columns
    if _image_columns is None:
        _image_columns = "input_modalities" in columns(cur, "models")
    if _image_columns:
        cur.execute("UPDATE models SET input_modalities = COALESCE(%s, input_modalities), "
                    "image_input_cost_per_million = COALESCE(%s, image_input_cost_per_million), "
                    "image_cost_per_image = COALESCE(%s, image_cost_per_image) WHERE model_name = %s",
                    (modalities, image_input, per_image or None, name))


_image_columns = None


def cmd_models(args):
    models = openrouter_models()
    if args.suggest or args.search:
        for provider in ([None] if args.search else PROVIDERS):
            mine = [m for m in models.values()
                    if (args.search.lower() in m["id"].lower() if args.search else m["id"].startswith(provider + "/"))]
            for m in sorted(mine, key=lambda m: m.get("created") or 0, reverse=True)[:args.top]:
                print(show(m))
            print()
        return

    if args.sync:
        with connect() as conn, conn.cursor() as cur:
            for m in models.values():
                upsert(cur, m["id"], m["type"], "openrouter", m["input"], m["cached"], m["output"], False)
                set_images(cur, m["id"], m["inputs"], None, m["per_image"])
        print(f"Synced {len(models)} OpenRouter models and prices (new ones are off; on/off unchanged for the rest).")
        return

    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM models")
        in_db = {m["model_name"]: m for m in cur.fetchall()}

    rows, problems, images = [], [], {}
    for kind, names in ALLOWLIST.items():
        for name in names:
            if "/" in name:                                      # OpenRouter's name and price
                m = models.get(name)
                if m is None:
                    problems.append(f"{name}: not on OpenRouter (look for the current name with --search)")
                    continue
                print(show(m))
                rows.append((name, kind, "openrouter", m["input"], m["cached"], m["output"]))
                images[name] = (m["inputs"], m["per_image"])
            else:                                                # OpenAI's own name: OpenAI's price, served via openai/<name>
                via = models.get("openai/" + name)
                mine = in_db.get(name)
                if mine:
                    price = (float(mine["input_cost_per_million"]), float(mine["cached_input_cost_per_million"]),
                             float(mine["output_cost_per_million"]))
                elif via:
                    price = (via["input"], via["cached"], via["output"])
                else:
                    problems.append(f"{name}: no price (not in the table, and openai/{name} isn't on OpenRouter)")
                    continue
                if not via and not args.openai_direct:
                    problems.append(f"{name}: openai/{name} isn't on OpenRouter, so it only works if the gateway sends "
                                    f"OpenAI names straight to OpenAI (OPENAI_DIRECT=true; then add --openai-direct here)")
                    continue
                compare = f"OpenRouter openai/{name}: in ${via['input']:.3f} out ${via['output']:.3f}" if via else "OpenAI only"
                print(f"{name:<42} {kind:<9} in ${price[0]:>6.3f}  out ${price[2]:>6.3f} per M  OpenAI's price. {compare}")
                rows.append((name, kind, "openai", *price))
                if via:                                          # OpenAI's model reads what OpenRouter's copy reads
                    images[name] = (via["inputs"], None)
    if problems:
        print("\nProblems:\n  " + "\n  ".join(problems))
    if not args.apply:
        print("\nNothing written. Run with --apply to switch these on (and everything else off).")
        return
    with connect() as conn, conn.cursor() as cur:
        for row in rows:
            upsert(cur, *row, True)
            if row[0] in images:
                set_images(cur, row[0], images[row[0]][0], None, images[row[0]][1])
        names = [r[0] for r in rows]
        cur.execute(f"UPDATE models SET is_active = (model_name IN ({', '.join(['%s'] * len(names))}))", names)
        print(f"\n{len(rows)} models switched on; all others off (kept, for the history of past requests).")
        if "staff_only" in columns(cur, "models"):
            staff = [n for n in STAFF_ONLY if n in names] or [""]
            cur.execute(f"UPDATE models SET staff_only = (model_name IN ({', '.join(['%s'] * len(staff))}))", staff)
            print(f"Staff only: {', '.join(n for n in staff if n) or 'none'}")
        elif STAFF_ONLY:
            print("WARNING: no staff_only column yet, so the STAFF_ONLY models are open to everyone. Run `migrate`, then this again.")


def cmd_openai_prices(args):
    """Load OpenAI's own list prices (standard tier, short context) from openai_prices.csv. Switches nothing on."""
    path = args.csv or os.path.join(os.path.dirname(os.path.abspath(__file__)), "openai_prices.csv")
    with open(path, newline="") as f:
        prices = list(csv.DictReader(f))
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM models WHERE model_name NOT LIKE '%%/%%'")
        before = {m["model_name"]: m for m in cur.fetchall()}
        for p in prices:
            name, kind = p["model"], p["model_type"]
            new = (float(p["input_per_million"]), float(p["cached_input_per_million"] or p["input_per_million"]),
                   float(p["output_per_million"] or 0))
            old = before.get(name)
            if old is None:
                note = "added (off)"
            else:
                was = (float(old["input_cost_per_million"]), float(old["cached_input_cost_per_million"]),
                       float(old["output_cost_per_million"]))
                note = "unchanged" if all(abs(a - b) < 1e-9 for a, b in zip(was, new)) else \
                    f"was in ${was[0]:g} cached ${was[1]:g} out ${was[2]:g}"
            upsert(cur, name, kind, "openai", *new, False)
            image_input = float(p["image_input_per_million"]) if p.get("image_input_per_million") else None
            if kind == "image":                                  # image models read text and images, and make images
                set_images(cur, name, "image,text", image_input)
            flag = "  (deprecated)" if p.get("deprecated") else ""
            image = f" image in ${image_input:g}" if image_input else ""
            print(f"{name:<26} {kind:<9} in ${new[0]:>6.3f} cached ${new[1]:>6.3f} out ${new[2]:>7.3f}{image}   {note}{flag}")
        listed = {p["model"] for p in prices}
        gone = [n for n, m in before.items() if n not in listed and m["is_active"]]
        if gone:
            print("\nSwitched on but not on OpenAI's current price list (prices left as they were):", ", ".join(gone))


def academic_year(when=None):
    """'2026-27' for any date from September 2026 to August 2027."""
    when = when or datetime.now()
    first = when.year if when.month >= 9 else when.year - 1
    return f"{first}-{str(first + 1)[2:]}"


def github_username(value):
    """The account name from whatever was entered: a profile link, a repo link, a github.io site, @name or a bare name."""
    text = (value or "").strip().removeprefix("@")
    for pattern in (r"github\.com/+([A-Za-z0-9-]+)", r"([A-Za-z0-9-]+)\.github\.io"):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", text) else None


def read_students(path, cohort, max_cost):
    """Rows of (github, name, max_cost, cohort) from either the course sheet (Name1, Name2, GitHub account)
    or a simple CSV (github, name, and optionally max_cost and cohort). Prints any rows it can't use."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    students, problems, seen = [], [], set()
    for i, r in enumerate(rows, start=2):                      # row 1 is the header
        r = {(k or "").strip(): (v or "").strip() for k, v in r.items()}
        raw = r.get("GitHub account") or r.get("github") or ""
        name = " ".join(x for x in (r.get("Name1"), r.get("Name2")) if x) or r.get("name", "")
        if not raw and not name:
            continue                                           # an empty row
        github = github_username(raw)
        if github is None:
            problems.append(f"row {i}: {name or '(no name)'}: no usable GitHub account in {raw!r}")
            continue
        if github.lower() in seen:
            problems.append(f"row {i}: {github} appears more than once; kept the first")
            continue
        seen.add(github.lower())
        students.append((github, name or github, float(r.get("max_cost") or max_cost), r.get("cohort") or cohort))
    for problem in problems:
        print("SKIPPED", problem)
    return students


def cmd_student(args):
    add_students([(github_username(args.github) or args.github, args.name or args.github, args.max, args.cohort)],
                 args.dry_run)


def cmd_students(args):
    add_students(read_students(args.csv, args.cohort, args.max), args.dry_run)


def add_students(rows, dry_run=False):
    if dry_run:
        for github, name, max_cost, cohort in rows:
            print(f"would add: {github:<28} {name:<30} ${max_cost:g}  {cohort}")
        print(f"\n{len(rows)} students. Nothing written (remove --dry-run to add them).")
        return
    with connect() as conn, conn.cursor() as cur:
        has_cohort = "cohort" in columns(cur, "students")
        for github, name, max_cost, cohort in rows:
            if has_cohort:
                cur.execute("""INSERT INTO students (student_id, name, max_cost, cohort) VALUES (%s, %s, %s, %s)
                               ON DUPLICATE KEY UPDATE name = VALUES(name), max_cost = VALUES(max_cost),
                                   cohort = VALUES(cohort)""", (github, name, max_cost, cohort))
            else:
                cur.execute("""INSERT INTO students (student_id, name, max_cost) VALUES (%s, %s, %s)
                               ON DUPLICATE KEY UPDATE name = VALUES(name), max_cost = VALUES(max_cost)""",
                            (github, name, max_cost))
            print(f"{'added' if cur.rowcount == 1 else 'updated' if cur.rowcount == 2 else 'unchanged'}: "
                  f"{github} (${max_cost:g}, {cohort})")
        if not has_cohort:
            print("\n(No cohort column yet: run `admin.py migrate`, then run this again to record the cohort.)")


def cmd_usage(args):
    with connect() as conn, conn.cursor() as cur:
        cohort = "s.cohort" if "cohort" in columns(cur, "students") else "NULL"
        where = f"WHERE {cohort} = %s" if args.cohort else ""
        cur.execute(f"""SELECT s.student_id, s.max_cost, {cohort} AS cohort, COUNT(r.student_id) AS requests,
                               COALESCE(SUM(r.cost), 0) AS spent, MAX(r.timestamp) AS last_used
                        FROM students s LEFT JOIN requests r ON r.student_id = s.student_id {where}
                        GROUP BY s.student_id, s.max_cost, cohort ORDER BY spent DESC""",
                    (args.cohort,) if args.cohort else ())
        rows = cur.fetchall()
    for r in rows:
        if r["requests"] or args.all:
            print(f"{r['student_id']:<28} {r['cohort'] or '-':<16} {r['requests']:>6} requests   "
                  f"${float(r['spent']):>7.4f} of ${float(r['max_cost']):.2f}   last {r['last_used'] or '-'}")
    print(f"\nTotal: ${sum(float(r['spent']) for r in rows):.2f} across {sum(1 for r in rows if r['requests'])} "
          f"of {len(rows)} students{' in ' + args.cohort if args.cohort else ''}")


def cmd_balance(args):
    """What's left on the course OpenRouter key, against what students could still spend."""
    try:
        credits = openrouter("/credits")
        bought, used = float(credits["total_credits"]), float(credits["total_usage"])
        print(f"OpenRouter account: ${bought:.2f} bought, ${used:.2f} used, ${bought - used:.2f} left")
        left = bought - used
    except Exception as e:
        print(f"(Couldn't read the account balance: {e})")
        left = None
    try:
        key = openrouter("/key")
        limit = key.get("limit")
        key_left = float(key.get("limit_remaining") or 0) if limit else None
        print(f"This API key: ${float(key.get('usage') or 0):.2f} used"
              + (f", limit ${float(limit):.2f}, ${float(key.get('limit_remaining') or 0):.2f} left" if limit else ", no limit of its own"))
    except Exception as e:
        print(f"(Couldn't read the key's details: {e})")
        key_left = None

    # Whose budgets count: one cohort, or by default everyone given access this academic year
    match = args.cohort or f"%{academic_year()}%"
    with connect() as conn, conn.cursor() as cur:
        cohort = "s.cohort" if "cohort" in columns(cur, "students") else "''"
        cur.execute(f"""SELECT COUNT(*) AS students, COALESCE(SUM(GREATEST(s.max_cost - COALESCE(r.spent, 0), 0)), 0) AS unspent
                        FROM students s LEFT JOIN (SELECT student_id, SUM(cost) AS spent FROM requests GROUP BY student_id) r
                        ON r.student_id = s.student_id WHERE {cohort} LIKE %s""", (match,))
        row = cur.fetchone()
    print(f"Students in {args.cohort or 'any cohort for ' + academic_year()}: {row['students']}, "
          f"with ${float(row['unspent']):.2f} of their budgets still unspent")
    if left is not None and left < float(row["unspent"]):
        print(f"WARNING: the account has less left (${left:.2f}) than students could still spend. "
              f"Top up OpenRouter, or lower max_cost.")
    if key_left is not None and key_left < float(row["unspent"]):
        print(f"WARNING: the key's own limit leaves ${key_left:.2f}, less than students could still spend. "
              f"Raise the key's limit at openrouter.ai/settings/keys. When it runs out, every request fails "
              f"with 'COURSE KEY PROBLEM' in the Lambda logs.")


def cmd_connections(args):
    """The database's connection limit, and how many connections are open now (and by whom)."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SHOW VARIABLES WHERE Variable_name IN ('max_connections', 'wait_timeout', 'version')")
        settings = {r["Variable_name"]: r["Value"] for r in cur.fetchall()}
        cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Threads_connected', 'Max_used_connections')")
        status = {r["Variable_name"]: r["Value"] for r in cur.fetchall()}
        cur.execute("SELECT user, SUBSTRING_INDEX(host, ':', 1) AS host, command, COUNT(*) AS n "
                    "FROM information_schema.processlist GROUP BY 1, 2, 3 ORDER BY n DESC")
        rows = cur.fetchall()
    print(f"MySQL {settings.get('version')}")
    print(f"max_connections:      {settings.get('max_connections')}  (the limit)")
    print(f"wait_timeout:         {settings.get('wait_timeout')} seconds  (how long an idle connection stays open)")
    print(f"Open now:             {status.get('Threads_connected')}")
    print(f"Most ever at once:    {status.get('Max_used_connections')}  (since the database last restarted)")
    print("\nOpen connections by user, address and state:")
    for r in rows:
        print(f"  {r['n']:>4}  {r['user']:<20} {r['host']:<20} {r['command']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("schema").set_defaults(func=cmd_schema)
    sub.add_parser("migrate").set_defaults(func=cmd_migrate)
    p = sub.add_parser("models")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--sync", action="store_true")
    p.add_argument("--suggest", action="store_true")
    p.add_argument("--search")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--openai-direct", action="store_true", help="the gateway sends OpenAI names to OpenAI itself")
    p.set_defaults(func=cmd_models)
    p = sub.add_parser("openai-prices")
    p.add_argument("csv", nargs="?", help="defaults to openai_prices.csv next to this script")
    p.set_defaults(func=cmd_openai_prices)
    this_year = f"PP434 {academic_year()}"
    p = sub.add_parser("student")
    p.add_argument("github", help="a username or any GitHub link")
    p.add_argument("--name")
    p.add_argument("--max", type=float, default=5.0)
    p.add_argument("--cohort", default=this_year, help=f'default "{this_year}"; e.g. "Capstone {academic_year()}"')
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_student)
    p = sub.add_parser("students")
    p.add_argument("csv")
    p.add_argument("--max", type=float, default=5.0)
    p.add_argument("--cohort", default=this_year, help=f'default "{this_year}"')
    p.add_argument("--dry-run", action="store_true", help="show who would be added, without writing")
    p.set_defaults(func=cmd_students)
    p = sub.add_parser("usage")
    p.add_argument("--all", action="store_true", help="include students with no requests")
    p.add_argument("--cohort", help='only this cohort, e.g. "PP434 2026-27"')
    p.set_defaults(func=cmd_usage)
    p = sub.add_parser("balance")
    p.add_argument("--cohort", help="only count this cohort's unspent budgets (default: every cohort this academic year)")
    p.set_defaults(func=cmd_balance)
    sub.add_parser("connections").set_defaults(func=cmd_connections)
    args = parser.parse_args()
    args.func(args)
