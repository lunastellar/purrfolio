# Purrfolio

A pastel "stock market" for overlooked shelter cats. Every cat on the board is a real cat waiting for adoption at Austin Animal Center, and every chart comes from the City of Austin's open shelter data.

Built by Kavya Kamath.

## What's on the site

- **Today's market:** the 12 cats who have waited longest for a home, refreshed every day.
- **Who's waiting right now:** how long all of today's available cats have waited.
- **Research:** analysis of 65,814 cat stays (October 2013 to May 2025), including survival-curve (Kaplan–Meier) estimates of time to adoption by coat color, age, season, health at intake and more.
- **How to help:** specific actions, each tied to a finding.

## How the daily update works

A GitHub Actions workflow (`.github/workflows/update.yml`) runs every morning:

1. `scripts/adoptable.py` opens the shelter's public adoption page in a headless browser and records which cats are listed as available today (`adoptable_ids.json`).
2. `scripts/update.py` pulls the latest intake and outcome records from the [City of Austin Open Data Portal](https://data.austintexas.gov/), works out which cats are still in the shelter's care and how long each has waited, keeps only today's adoptable cats, and writes `data.json`.
3. The workflow commits any changes and republishes the site with GitHub Pages.

If the adoption page can't be read, the board falls back to cats in the shelter's care and says so. If the open data portal is down, yesterday's board stays up.

You can also run the update by hand from the **Actions** tab → **Daily board update** → **Run workflow**.

## Data sources

- Austin Animal Center Intakes and Outcomes, October 2013 – May 2025 (datasets `wter-evkm`, `9t4d-g238`)
- Austin Animal Center Intakes and Outcomes, May 2025 onward, refreshed hourly (datasets `pyqf-r2dc`, `gsvs-ypi7`)
- Austin Animal Center's public adoption listings

## Limits

The research shows patterns, not proof of cause. The data has no photos or bios, so it can't separate a cat's coat or age from how the cat was presented.
