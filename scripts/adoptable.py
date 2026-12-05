"""Record which cats Austin Animal Center lists as available for adoption today.

Opens the shelter's public adoption page in a headless browser, filters to
cats the same way a visitor would, pages through the results and saves the
shelter ID numbers to adoptable_ids.json. If anything goes wrong, the old
file is left alone and update.py falls back to "in the shelter's care".
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = "https://adopt.adopets.com/shelter/austin-animal-center"


def ids_on_page(page):
    text = page.locator("main").inner_text()
    text = text.split("Apply")[-1]
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    found = []
    for i in range(len(lines) - 3):
        if lines[i + 1] in ("Male", "Female", "Unknown") and lines[i + 2] == "." and lines[i + 3].isdigit():
            found.append(lines[i + 3])
    return found


def main():
    ids = set()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(URL, wait_until="networkidle", timeout=90000)
        page.get_by_text("Species", exact=True).first.click()
        page.get_by_text("Cat", exact=True).first.click()
        page.get_by_text("Apply", exact=True).first.click()
        page.wait_for_timeout(4000)
        for _ in range(80):
            current = ids_on_page(page)
            ids.update(current)
            nxt = page.get_by_text("Next", exact=True)
            if nxt.count() == 0:
                break
            before = ",".join(current)
            nxt.first.click()
            changed = False
            for _ in range(40):
                page.wait_for_timeout(300)
                if ",".join(ids_on_page(page)) != before:
                    changed = True
                    break
            if not changed:
                break
        browser.close()

    if len(ids) < 20:
        print(f"Only found {len(ids)} cats; keeping the previous list.", file=sys.stderr)
        return 0
    now = datetime.now(timezone.utc).astimezone(ZoneInfo("America/Chicago"))
    (ROOT / "adoptable_ids.json").write_text(json.dumps({"checked_at": now.isoformat(), "ids": sorted(ids, key=int)}, indent=0) + "\n")
    print(f"Saved {len(ids)} adoptable cat IDs.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Could not read the adoption page: {e}", file=sys.stderr)
        sys.exit(0)
