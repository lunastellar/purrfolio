"""Record which cats Austin Animal Center lists as available for adoption today.

The shelter's public adoption page doesn't keep a fixed order from page to
page, so paging through it misses some cats. This script:

1. pages through the listings twice and keeps every shelter ID it sees;
2. looks up every remaining cat in the shelter's care (candidates.json, from
   `update.py --candidates`) by ID in the page's search box, the same way a
   visitor would.

The result goes to adoptable_ids.json. If anything goes wrong, the old file is
left alone and update.py falls back to "in the shelter's care".
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = "https://adopt.adopets.com/shelter/austin-animal-center"
SEARCH = "Search by pet name or ID"


def ids_on_page(page):
    text = page.locator("main").inner_text().split("Apply")[-1]
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    return [lines[i + 3] for i in range(len(lines) - 3)
            if lines[i + 1] in ("Male", "Female", "Unknown") and lines[i + 2] == "." and lines[i + 3].isdigit()]


def open_listing(page):
    page.goto(URL, wait_until="networkidle", timeout=90000)
    page.wait_for_timeout(2000)


def page_through(page):
    seen = set()
    open_listing(page)
    for _ in range(120):
        current = ids_on_page(page)
        seen.update(current)
        nxt = page.get_by_text("Next", exact=True)
        if nxt.count() == 0:
            break
        before = ",".join(current)
        nxt.first.click()
        for _ in range(40):
            page.wait_for_timeout(300)
            if ",".join(ids_on_page(page)) != before:
                break
        else:
            break
    return seen


def is_listed(page, box, aid):
    box.fill(aid)
    box.press("Enter")
    for tick in range(20):
        page.wait_for_timeout(300)
        found = ids_on_page(page)
        if aid in found:
            return True
        if tick > 8 and aid not in found:
            return False
    return False


def main():
    cands_path = ROOT / "candidates.json"
    candidates = json.loads(cands_path.read_text()) if cands_path.exists() else []
    listed = set()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for _ in range(2):
            listed |= page_through(page)
        print(f"Paging found {len(listed)} listed pets.")
        open_listing(page)
        box = page.get_by_placeholder(SEARCH).first
        checked = 0
        for aid in candidates:
            if aid in listed:
                continue
            checked += 1
            if is_listed(page, box, aid):
                listed.add(aid)
        print(f"Looked up {checked} more cats by ID.")
        browser.close()

    cats = listed & set(candidates) if candidates else listed
    if len(cats) < 20:
        print(f"Only found {len(cats)} cats; keeping the previous list.", file=sys.stderr)
        return 0
    now = datetime.now(timezone.utc).astimezone(ZoneInfo("America/Chicago"))
    (ROOT / "adoptable_ids.json").write_text(
        json.dumps({"checked_at": now.isoformat(), "ids": sorted(cats, key=int)}, indent=0) + "\n")
    print(f"Saved {len(cats)} adoptable cat IDs.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Could not read the adoption page: {e}", file=sys.stderr)
        sys.exit(0)
