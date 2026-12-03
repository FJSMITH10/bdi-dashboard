"""
Daily job: fetch the Baltic Dry Index and its components, save them to
data/bdi_history.csv, then ask Claude for a short broker-style market comment.

Run by GitHub Actions on a schedule (see .github/workflows/daily-update.yml),
or by hand:  python fetch_bdi.py

Needs two environment variables (set as GitHub secrets):
  OILPRICE_API_KEY   - free key from oilpriceapi.com
  ANTHROPIC_API_KEY  - key from console.anthropic.com (optional: without it
                       the numbers still update, just with no AI comment)
"""

import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

API_URL = "https://api.oilpriceapi.com/v1/prices/latest"

# Column name in our CSV -> OilPriceAPI code
INDICES = {
    "BDI": "BALTIC_DRY_INDEX",
    "BCI": "BALTIC_CAPESIZE_INDEX",
    "BPI": "BALTIC_PANAMAX_INDEX",
    "BSI": "BALTIC_SUPRAMAX_INDEX",
}

DATA_DIR = Path(__file__).parent / "data"
HISTORY_CSV = DATA_DIR / "bdi_history.csv"
COMMENTARY_JSON = DATA_DIR / "commentary.json"
COLUMNS = ["date"] + list(INDICES)

CLAUDE_MODEL = "claude-sonnet-5-5"


def fetch_latest(code: str, api_key: str) -> tuple[str, float] | None:
    """Return (publication date YYYY-MM-DD, value) for one index, or None."""
    resp = requests.get(
        API_URL,
        params={"by_code": code},
        headers={"Authorization": f"Token {api_key}"},
        timeout=30,
    )
    if resp.status_code != 200:
        print(f"  {code}: HTTP {resp.status_code} - {resp.text[:200]}")
        return None
    data = resp.json().get("data") or {}
    price = data.get("price")
    # as_of = when the Baltic published it; created_at = when the API stored it
    stamp = data.get("as_of") or data.get("created_at")
    if price is None or not stamp:
        print(f"  {code}: unexpected response {data}")
        return None
    return stamp[:10], float(price)


def load_history() -> list[dict]:
    if not HISTORY_CSV.exists():
        return []
    with HISTORY_CSV.open(newline="") as f:
        return list(csv.DictReader(f))


def save_history(rows: list[dict]) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    rows = sorted(rows, key=lambda r: r["date"])
    with HISTORY_CSV.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r.get(c, "") for c in COLUMNS})


def update_history(api_key: str) -> tuple[list[dict], bool]:
    """Fetch today's values and merge them into the CSV. Returns (rows, changed)."""
    fetched = {}
    for col, code in INDICES.items():
        result = fetch_latest(code, api_key)
        if result:
            fetched[col] = result
            print(f"  {col}: {result[1]:,.0f} (published {result[0]})")

    if "BDI" not in fetched:
        print("Could not get the BDI - nothing saved.")
        return load_history(), False

    pub_date = fetched["BDI"][0]
    rows = load_history()
    by_date = {r["date"]: r for r in rows}
    row = by_date.get(pub_date, {"date": pub_date})
    before = dict(row)
    for col, (d, value) in fetched.items():
        if d == pub_date:  # only store components published the same day
            row[col] = f"{value:g}"
    by_date[pub_date] = row
    changed = row != before
    rows = list(by_date.values())
    save_history(rows)
    print("Saved new values." if changed else "No new publication since last run.")
    return sorted(rows, key=lambda r: r["date"]), changed


def summarise(rows: list[dict]) -> str:
    """Plain-text table of recent readings for Claude to comment on."""
    recent = rows[-30:]
    lines = ["date," + ",".join(INDICES)]
    for r in recent:
        lines.append(",".join([r["date"]] + [r.get(c, "") or "n/a" for c in INDICES]))
    return "\n".join(lines)


def write_commentary(rows: list[dict]) -> None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("No ANTHROPIC_API_KEY set - skipping AI commentary.")
        return
    import anthropic

    client = anthropic.Anthropic(api_key=key)
    prompt = f"""You are writing the daily dry bulk market comment for a London shipbroking desk.

Below are the most recent Baltic Exchange readings (index points). BDI is the composite;
BCI = Capesize, BPI = Panamax, BSI = Supramax. Blank or n/a means no reading.

{summarise(rows)}

Write today's report for brokers. Reply with JSON only, in exactly this shape:
{{"headline": "<one punchy line, max 12 words, e.g. 'Capes lift BDI to three-week high'>",
  "text": "<the report body, max 180 words>"}}

The body should have short paragraphs separated by a newline:
1. Overview: the latest BDI level and its day-on-day and week-on-week move (state % changes).
2. Capesize, then Panamax, then Supramax: one or two sentences each on the move and the trend.
3. One closing line on the overall picture (e.g. segments diverging, momentum building or fading).

Rules: use ONLY the numbers above. Do not invent figures, fixtures, cargoes or news
events, and do not speculate about causes you cannot see in the data. If there is too
little history for a comparison, say so plainly. Write in British English, in the
brisk, factual tone of a shipbroker's market report."""

    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=700,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text").strip()
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        parsed = json.loads(raw[start:end])
        headline, text = parsed["headline"].strip(), parsed["text"].strip()
    except (ValueError, KeyError):
        # If Claude didn't return clean JSON, keep the text anyway
        headline, text = "Dry bulk market update", raw
    COMMENTARY_JSON.write_text(
        json.dumps(
            {
                "as_of": rows[-1]["date"],
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "headline": headline,
                "text": text,
            },
            indent=2,
        )
    )
    print(f"Commentary written:\n{headline}\n{text}")


def main() -> int:
    api_key = os.environ.get("OILPRICE_API_KEY")
    if not api_key:
        print("Set OILPRICE_API_KEY first.")
        return 1
    print("Fetching latest Baltic indices...")
    rows, changed = update_history(api_key)
    if not rows:
        return 1
    # Only spend a Claude call when there's a new reading (or no comment yet)
    if changed or not COMMENTARY_JSON.exists():
        write_commentary(rows)
    # Build and email the broker report once per new publication
    if changed:
        from report import make_report
        make_report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
