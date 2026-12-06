"""Refresh data.json for the Purrfolio market board.

Pulls Austin Animal Center intakes and outcomes (May 2025 onward) from the
City of Austin Open Data Portal, works out which cats are still in the
shelter's care and how long each has waited, keeps only cats on today's
adoptable list (adoptable_ids.json, written by adoptable.py) when that list
is fresh, and writes the numbers the page shows.

Standard library only, so the GitHub Action needs no installs for this step.
"""
import json
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://data.austintexas.gov/resource/"
INTAKES = "pyqf-r2dc"
OUTCOMES = "gsvs-ypi7"
AUSTIN = ZoneInfo("America/Chicago")
TOP_N = 12
MAX_LIST_AGE = timedelta(days=3)


def fetch(dataset, select):
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({
            "$where": "type in('Cat','Kitten')",
            "$select": select,
            "$order": ":id",
            "$limit": 50000,
            "$offset": offset,
        })
        req = urllib.request.Request(BASE + dataset + ".json?" + q,
                                     headers={"User-Agent": "purrfolio-daily-update"})
        with urllib.request.urlopen(req, timeout=120) as r:
            batch = json.load(r)
        rows += batch
        if len(batch) < 50000:
            return rows
        offset += 50000


def parse(ts):
    return datetime.fromisoformat(ts[:19]).replace(tzinfo=AUSTIN)


def coat_label(c1, c2, breed):
    c1 = (c1 or "").strip()
    c2 = (c2 or "").strip()
    label = c1.capitalize() if c1 else "Unknown coat"
    if c2 and c2.lower() != c1.lower():
        label += " & " + c2.lower()
    b = (breed or "").lower()
    if "long hair" in b:
        label += ", long hair"
    elif "medium hair" in b:
        label += ", medium hair"
    return label


def compute(intakes, outcomes, now, adoptable=None):
    last_in, last_out = {}, {}
    for r in intakes:
        if r.get("source_date") and (r["animal_id"] not in last_in or r["source_date"] > last_in[r["animal_id"]]["source_date"]):
            last_in[r["animal_id"]] = r
    for r in outcomes:
        if r.get("outcome_date") and (r["animal_id"] not in last_out or r["outcome_date"] > last_out[r["animal_id"]]["outcome_date"]):
            last_out[r["animal_id"]] = r

    cats = []
    for aid, i in last_in.items():
        o = last_out.get(aid)
        if o and o["outcome_date"] >= i["source_date"]:
            continue  # left the shelter after this intake
        if adoptable is not None and aid not in adoptable:
            continue
        days = (now - parse(i["source_date"])).days
        if days < 0:
            continue
        age = None
        if i.get("date_of_birth"):
            age = round((now - parse(i["date_of_birth"])).days / 365.25, 1)
        name = " ".join((i.get("name_at_intake") or "").split()) or "Unnamed cat"
        cats.append({"id": aid, "n": name, "days": days, "age": age,
                     "sex": i.get("sex") or "Unknown",
                     "coat": coat_label(i.get("primary_color"), i.get("secondary_color"), i.get("primary_breed"))})

    cats.sort(key=lambda c: (-c["days"], c["n"]))
    buckets = [["Under 30 days", 0], ["30–89 days", 0], ["90–179 days", 0], ["180+ days", 0]]
    for c in cats:
        d = c["days"]
        buckets[0 if d < 30 else 1 if d < 90 else 2 if d < 180 else 3][1] += 1
    adults = [c["days"] for c in cats if c["age"] is not None and c["age"] >= 1]
    kittens = [c["days"] for c in cats if c["age"] is not None and c["age"] < 1]
    med = lambda xs: int(statistics.median_low(xs)) if xs else 0
    return {
        "available": len(cats),
        "cats": cats[:TOP_N],
        "buckets": buckets,
        "adult": {"n": len(adults), "med": med(adults)},
        "kitten": {"n": len(kittens), "med": med(kittens)},
        "seniors": sum(1 for c in cats if c["age"] is not None and c["age"] >= 7),
    }


def compute_all(intakes, outcomes, now):
    """All cats in care, longest wait first (no top-N cut)."""
    global TOP_N
    keep, TOP_N = TOP_N, 10**6
    try:
        return compute(intakes, outcomes, now, None)["cats"]
    finally:
        TOP_N = keep


def load_adoptable(now):
    p = ROOT / "adoptable_ids.json"
    if not p.exists():
        return None
    data = json.loads(p.read_text())
    checked = datetime.fromisoformat(data["checked_at"])
    if now - checked > MAX_LIST_AGE or len(data.get("ids", [])) < 20:
        return None
    return set(data["ids"])


def main():
    now = datetime.now(timezone.utc).astimezone(AUSTIN)
    candidates_only = "--candidates" in sys.argv
    try:
        intakes = fetch(INTAKES, "animal_id,source_date,name_at_intake,sex,primary_breed,primary_color,secondary_color,date_of_birth")
        outcomes = fetch(OUTCOMES, "animal_id,outcome_date")
    except Exception as e:  # keep yesterday's board rather than publish a broken one
        print(f"Could not reach the open data portal: {e}", file=sys.stderr)
        return 0
    if candidates_only:
        # Every cat still in the shelter's care, longest wait first, for adoptable.py to check one by one.
        allcats = compute_all(intakes, outcomes, now)
        (ROOT / "candidates.json").write_text(json.dumps([c["id"] for c in allcats]) + "\n")
        print(f"{len(allcats)} cats in care written as candidates.")
        return 0
    adoptable = load_adoptable(now)
    result = compute(intakes, outcomes, now, adoptable)
    if result["available"] == 0:
        print("No cats found; leaving data.json unchanged.", file=sys.stderr)
        return 0
    out = {"updated": now.date().isoformat(), "checked": adoptable is not None, **result}
    (ROOT / "data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(f"{out['available']} cats; longest wait {out['cats'][0]['n']} at {out['cats'][0]['days']} days; adoptable list used: {out['checked']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
