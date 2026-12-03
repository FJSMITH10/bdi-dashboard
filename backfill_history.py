"""
OPTIONAL one-off: load the past year of readings so the charts aren't empty
on day one. OilPriceAPI only serves history on a paid plan or during the free
7-day trial, so run this once while the trial is active:

    OILPRICE_API_KEY=your_key python backfill_history.py

Without it the dashboard simply builds up its history one day at a time.
"""

import os
import sys

import requests

from fetch_bdi import INDICES, load_history, save_history

URL = "https://api.oilpriceapi.com/v1/prices/past_year"


def extract_points(payload: dict) -> list[tuple[str, float]]:
    """Pull (date, value) pairs out of the response, tolerating a few shapes."""
    data = payload.get("data", payload)
    items = data.get("prices") if isinstance(data, dict) else data
    points = []
    for p in items or []:
        price = p.get("price")
        stamp = p.get("as_of") or p.get("created_at") or p.get("date")
        if price is not None and stamp:
            points.append((str(stamp)[:10], float(price)))
    return points


def main() -> int:
    key = os.environ.get("OILPRICE_API_KEY")
    if not key:
        print("Set OILPRICE_API_KEY first.")
        return 1
    by_date = {r["date"]: r for r in load_history()}
    for col, code in INDICES.items():
        resp = requests.get(
            URL,
            params={"by_code": code},
            headers={"Authorization": f"Token {key}"},
            timeout=60,
        )
        if resp.status_code == 402:
            print("History needs a paid plan or active trial (HTTP 402). Skipping backfill.")
            return 1
        if resp.status_code != 200:
            print(f"{code}: HTTP {resp.status_code} - {resp.text[:200]}")
            continue
        points = extract_points(resp.json())
        # Several points can share a date; keep the last one for each day
        for d, v in sorted(points):
            by_date.setdefault(d, {"date": d})[col] = f"{v:g}"
        print(f"{col}: {len(points)} points")
    save_history(list(by_date.values()))
    print(f"History now has {len(by_date)} days.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
