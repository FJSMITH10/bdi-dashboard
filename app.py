"""
Streamlit dashboard for the Baltic Dry Index.
Run locally:  streamlit run app.py
Or deploy free on Streamlit Community Cloud (see README).
"""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA_DIR = Path(__file__).parent / "data"
HISTORY_CSV = DATA_DIR / "bdi_history.csv"
COMMENTARY_JSON = DATA_DIR / "commentary.json"

NAMES = {
    "BDI": "Baltic Dry Index",
    "BCI": "Capesize (BCI)",
    "BPI": "Panamax (BPI)",
    "BSI": "Supramax (BSI)",
}
COLOURS = {"BDI": "#1f3b63", "BCI": "#c0392b", "BPI": "#2e86c1", "BSI": "#27ae60"}

st.set_page_config(page_title="Dry Bulk Desk", page_icon="⚓", layout="wide")


@st.cache_data(ttl=600)
def load() -> pd.DataFrame:
    if not HISTORY_CSV.exists():
        return pd.DataFrame()
    df = pd.read_csv(HISTORY_CSV, parse_dates=["date"]).sort_values("date")
    return df.set_index("date")


def change(series: pd.Series, periods: int) -> float | None:
    s = series.dropna()
    if len(s) <= periods:
        return None
    return (s.iloc[-1] / s.iloc[-1 - periods] - 1) * 100


df = load()

st.title("⚓ Dry Bulk Desk")
st.caption("Baltic Exchange dry bulk indices, updated each London business day.")

if df.empty:
    st.info("No data yet. Run `python fetch_bdi.py` (or wait for the daily job) to pull the first reading.")
    st.stop()

latest_date = df.index[-1]
st.subheader(f"Latest: {latest_date:%A %d %B %Y}")

# --- Headline tiles -------------------------------------------------------
cols = st.columns(len(NAMES))
for col, (code, name) in zip(cols, NAMES.items()):
    if code not in df or df[code].dropna().empty:
        col.metric(name, "n/a")
        continue
    s = df[code].dropna()
    d1 = change(s, 1)
    col.metric(
        name,
        f"{s.iloc[-1]:,.0f}",
        f"{d1:+.1f}% d/d" if d1 is not None else None,
    )

# --- AI market comment ----------------------------------------------------
st.markdown("### Market comment")
if COMMENTARY_JSON.exists():
    c = json.loads(COMMENTARY_JSON.read_text())
    if c.get("headline"):
        st.markdown(f"**{c['headline']}**")
    for para in c["text"].split("\n"):
        if para.strip():
            st.write(para)
    st.caption(f"AI-generated from the index data as of {c['as_of']}. Check before sending to clients.")
else:
    st.caption("No AI comment yet. Add an ANTHROPIC_API_KEY to switch this on.")

# --- Chart ----------------------------------------------------------------
st.markdown("### Trend")
left, right = st.columns([3, 1])
with right:
    window = st.radio("Period", ["1M", "3M", "6M", "1Y", "All"], index=2, horizontal=True)
    shown = st.multiselect("Indices", list(NAMES), default=["BDI", "BCI", "BPI", "BSI"])
days = {"1M": 31, "3M": 92, "6M": 183, "1Y": 366}.get(window)
view = df[df.index >= latest_date - pd.Timedelta(days=days)] if days else df

fig = go.Figure()
for code in shown:
    if code in view:
        fig.add_trace(go.Scatter(
            x=view.index, y=view[code], name=NAMES[code], mode="lines",
            line=dict(color=COLOURS[code], width=3 if code == "BDI" else 1.8),
            connectgaps=True,
        ))
fig.update_layout(
    height=420, margin=dict(l=10, r=10, t=10, b=10),
    yaxis_title="Index points", hovermode="x unified",
    legend=dict(orientation="h", y=-0.15),
)
with left:
    st.plotly_chart(fig, use_container_width=True)

# --- Stats table ----------------------------------------------------------
st.markdown("### Moves and ranges")
rows = []
for code, name in NAMES.items():
    if code not in df or df[code].dropna().empty:
        continue
    s = df[code].dropna()
    year = s[s.index >= latest_date - pd.Timedelta(days=365)]
    fmt = lambda v: f"{v:+.1f}%" if v is not None else "–"
    rows.append({
        "Index": name,
        "Latest": f"{s.iloc[-1]:,.0f}",
        "1 day": fmt(change(s, 1)),
        "1 week": fmt(change(s, 5)),
        "1 month": fmt(change(s, 21)),
        "52-wk high": f"{year.max():,.0f}",
        "52-wk low": f"{year.min():,.0f}",
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
st.caption(f"{len(df)} trading days of history stored. Moves use trading days (1 week = 5, 1 month = 21).")

st.download_button("Download history (CSV)", HISTORY_CSV.read_bytes(), "bdi_history.csv", "text/csv")

st.divider()
st.caption(
    "Index data © Baltic Exchange, via OilPriceAPI. Prototype for internal demo use: "
    "commercial or client-facing use needs a Baltic Exchange data licence."
)
