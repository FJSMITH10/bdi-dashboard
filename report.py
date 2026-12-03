"""
Builds the daily broker report from the stored index history and Claude's
commentary, saves it as an HTML file, and (optionally) emails it.

Called automatically by fetch_bdi.py after each new publication.
You can also run it by hand:  python report.py

Email settings (set as GitHub secrets; leave unset to skip emailing):
  SMTP_USER       - the Gmail address that sends the report
  SMTP_PASSWORD   - a Gmail *app password* (not your normal password)
  REPORT_TO       - who receives it; separate several addresses with commas
"""

import json
import os
import smtplib
from email.message import EmailMessage
from html import escape
from pathlib import Path

import csv

DATA_DIR = Path(__file__).parent / "data"
HISTORY_CSV = DATA_DIR / "bdi_history.csv"
COMMENTARY_JSON = DATA_DIR / "commentary.json"
REPORTS_DIR = DATA_DIR / "reports"

NAMES = {
    "BDI": "Baltic Dry Index",
    "BCI": "Capesize",
    "BPI": "Panamax",
    "BSI": "Supramax",
}


def load_series() -> tuple[list[str], dict[str, list[tuple[str, float]]]]:
    with HISTORY_CSV.open(newline="") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: r["date"])
    series = {}
    for code in NAMES:
        series[code] = [(r["date"], float(r[code])) for r in rows if r.get(code)]
    return [r["date"] for r in rows], series


def pct(points: list[tuple[str, float]], back: int) -> float | None:
    if len(points) <= back:
        return None
    old = points[-1 - back][1]
    return (points[-1][1] / old - 1) * 100 if old else None


def stats_rows(series) -> list[dict]:
    out = []
    for code, name in NAMES.items():
        pts = series[code]
        if not pts:
            continue
        year = [v for d, v in pts[-252:]]  # ~252 trading days in a year
        out.append({
            "name": name,
            "latest": pts[-1][1],
            "d1": pct(pts, 1),
            "w1": pct(pts, 5),
            "m1": pct(pts, 21),
            "hi": max(year),
            "lo": min(year),
        })
    return out


def fmt_pct(v: float | None) -> str:
    return "–" if v is None else f"{v:+.1f}%"


def colour(v: float | None) -> str:
    if v is None or abs(v) < 0.05:
        return "#555"
    return "#1a7f37" if v > 0 else "#c0392b"


def build_html(date: str, rows: list[dict], comment: dict | None) -> str:
    table_rows = "".join(
        f"<tr><td style='padding:6px 10px;text-align:left'><b>{escape(r['name'])}</b></td>"
        f"<td style='padding:6px 10px'>{r['latest']:,.0f}</td>"
        + "".join(
            f"<td style='padding:6px 10px;color:{colour(r[k])}'>{fmt_pct(r[k])}</td>"
            for k in ("d1", "w1", "m1")
        )
        + f"<td style='padding:6px 10px'>{r['lo']:,.0f} – {r['hi']:,.0f}</td></tr>"
        for r in rows
    )

    if comment and comment.get("as_of") == date:
        headline = escape(comment.get("headline", ""))
        paras = "".join(
            f"<p style='margin:0 0 10px'>{escape(p)}</p>"
            for p in comment.get("text", "").split("\n") if p.strip()
        )
        commentary = (
            f"<h3 style='margin:20px 0 6px'>{headline}</h3>{paras}"
            "<p style='font-size:12px;color:#777'>Commentary is AI-generated from the index "
            "figures above. Check before forwarding to clients.</p>"
        )
    else:
        commentary = "<p style='color:#777'>No AI commentary for today.</p>"

    return f"""<!DOCTYPE html>
<html><body style="font-family:Arial,Helvetica,sans-serif;color:#222;max-width:680px;margin:auto">
<h2 style="margin-bottom:2px">Dry Bulk Daily – {escape(date)}</h2>
<p style="margin-top:0;color:#666">Baltic Exchange dry bulk indices (index points)</p>
<table style="border-collapse:collapse;width:100%;text-align:right;font-size:14px">
<tr style="background:#1f3b63;color:#fff">
<th style="padding:6px 10px;text-align:left">Index</th><th style="padding:6px 10px">Latest</th>
<th style="padding:6px 10px">1 day</th><th style="padding:6px 10px">1 week</th>
<th style="padding:6px 10px">1 month</th><th style="padding:6px 10px">52-wk range</th></tr>
{table_rows}
</table>
{commentary}
<hr style="border:none;border-top:1px solid #ddd;margin-top:24px">
<p style="font-size:11px;color:#999">Index data © Baltic Exchange via OilPriceAPI.
Internal prototype – commercial use requires a Baltic Exchange data licence.</p>
</body></html>"""


def build_text(date: str, rows: list[dict], comment: dict | None) -> str:
    lines = [f"DRY BULK DAILY – {date}", ""]
    for r in rows:
        lines.append(
            f"{r['name']:<17}{r['latest']:>7,.0f}   d/d {fmt_pct(r['d1']):>7}"
            f"   w/w {fmt_pct(r['w1']):>7}   m/m {fmt_pct(r['m1']):>7}"
        )
    if comment and comment.get("as_of") == date:
        lines += ["", comment.get("headline", ""), "", comment.get("text", ""),
                  "", "(AI-generated commentary – check before forwarding.)"]
    return "\n".join(lines)


def send_email(subject: str, html: str, text: str) -> None:
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    to = os.environ.get("REPORT_TO")
    if not (user and password and to):
        print("Email settings not set - report saved but not emailed.")
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    with smtplib.SMTP_SSL(host, 465) as s:
        s.login(user, password)
        s.send_message(msg)
    print(f"Report emailed to {to}")


def make_report(send: bool = True) -> Path | None:
    if not HISTORY_CSV.exists():
        print("No history yet - nothing to report.")
        return None
    dates, series = load_series()
    if not series["BDI"]:
        return None
    date = series["BDI"][-1][0]
    rows = stats_rows(series)
    comment = json.loads(COMMENTARY_JSON.read_text()) if COMMENTARY_JSON.exists() else None

    html = build_html(date, rows, comment)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / f"report_{date}.html"
    path.write_text(html)
    print(f"Report saved: {path.name}")

    if send:
        bdi = rows[0]
        subject = f"Dry Bulk Daily {date}: BDI {bdi['latest']:,.0f} ({fmt_pct(bdi['d1'])})"
        send_email(subject, html, build_text(date, rows, comment))
    return path


if __name__ == "__main__":
    make_report()
