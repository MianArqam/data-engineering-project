"""
Download domestic league CSVs from football-data.co.uk and optionally emit a demo UCL file.

Run from repo root: python scripts/download_raw_data.py
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
LEAGUES_DIR = ROOT / "data" / "raw" / "leagues"
UCL_DIR = ROOT / "data" / "raw" / "ucl"

# Recent season folders supported by mmz4281 layout (four-digit pair per site).
SEASONS = ["2122", "2223", "2324"]

# Premier League / La Liga / Ligue 1
DIV_FILES = [
    ("E0", "prem"),
    ("SP1", "liga"),
    ("F1", "ligue1"),
]

BASE_TMPL = "https://www.football-data.co.uk/mmz4281/{season}/{div}.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (education; hybrid-data-engineering-pipeline)"
    )
}


def fetch_csv(url: str) -> bytes:
    r = requests.get(url, timeout=60, headers=HEADERS)
    r.raise_for_status()
    return r.content


def write_sample_ucl() -> Path:
    UCL_DIR.mkdir(parents=True, exist_ok=True)
    out = UCL_DIR / "ucl_sample.csv"
    rows = []
    rnd = ("Group A", "R16", "QF")
    clubs = ["Real Madrid", "Bayern München", "Man City", "PSG", "Barcelona", "Inter Milan"]
    sid = 0
    for season_years in [(2021, 2022), (2022, 2023), (2023, 2024)]:
        label = f"{season_years[0]}-{str(season_years[1])[-2:]}"
        for i in range(40):
            h = clubs[i % len(clubs)]
            a = clubs[(i + 2) % len(clubs)]
            rows.append(
                {
                    "season_label": label,
                    "round": rnd[i % len(rnd)],
                    "match_date": f"{season_years[0]}-{(i % 11) + 3:02d}-{(i % 26) + 1:02d}",
                    "home_team": h,
                    "away_team": a,
                    "goals_home": (i % 4),
                    "goals_away": ((i + 1) % 3),
                    "notes": "synthetic-sample-replace-with-kaggle",
                    "sid": sid,
                }
            )
            sid += 1
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return out


def main() -> int:
    LEAGUES_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    failures: list[tuple[str, str]] = []
    for season in SEASONS:
        for div, label in DIV_FILES:
            url = BASE_TMPL.format(season=season, div=div)
            target = LEAGUES_DIR / f"{season}_{div}_{label}.csv"
            try:
                data = fetch_csv(url)
                target.write_bytes(data)
                ok += 1
                print(f"[ok] {url} -> {target}")
            except Exception as exc:
                failures.append((url, str(exc)))
                print(f"[skip] {url} ({exc})")

    ucl_demo = write_sample_ucl()
    print(f"[ok] wrote demo UCL file {ucl_demo}")

    print(f"\nDownloaded {ok} league files.")
    if failures:
        print("Some downloads failed — check firewall/DNS.")
        return 1 if ok == 0 else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
