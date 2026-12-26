"""About & Method: what this project is, where the data comes from, and its limits."""
import pandas as pd
import streamlit as st

from tracker import curated
from tracker.config import AUTHOR, CURATED_DIR
from tracker.ui import page_setup

page_setup("About me & method", "Who built this, why, where the data comes from, and what it can't tell you.",
           kicker="Project", live=False)

# ------------------------------------------------------------------ about me
st.markdown(f"""
<div class="amt-profile">
  <div class="amt-avatar">{AUTHOR['name'][:1]}</div>
  <div>
    <div style="font-size:1.35rem;font-weight:700">{AUTHOR['name']}</div>
    <div style="opacity:.8">{AUTHOR['headline']}</div>
    <div style="margin-top:.45rem;font-size:.95rem">I built this dashboard to learn Python data analysis on a real
    question I cared about: why the RAM for my PC had suddenly become so expensive. It combines live market data,
    hand-researched industry figures and a web scraper for shop prices.</div>
  </div>
</div>
""", unsafe_allow_html=True)
links = [("LinkedIn", AUTHOR.get("linkedin"), ":material/work:"), ("GitHub", AUTHOR.get("github"), ":material/code:"),
         ("Email", f"mailto:{AUTHOR['email']}" if AUTHOR.get("email") else "", ":material/mail:")]
links = [l for l in links if l[1]]
if links:
    for col, (label, url, icon) in zip(st.columns(len(links) + 3)[:len(links)], links):
        col.link_button(label, url, icon=icon, width="stretch")
st.write("")

st.markdown("""
**Skills this project shows**
- **Python data analysis:** pandas and NumPy for returns, volatility, Sharpe ratios, beta, drawdowns, correlation and
  a market-concentration index (HHI)
- **Data engineering:** live APIs with caching and fallbacks, a polite web scraper storing prices in SQLite, and a
  daily automated refresh with GitHub Actions
- **Research:** industry data sourced from TrendForce, Counterpoint and company filings, with a source and
  confidence rating on every number
- **Communication:** interactive Plotly charts and plain-English explanations for non-specialists
""")
st.divider()

a, b = st.columns([3, 2], gap="large")
with a:
    st.markdown(
        """
### Why I built it
I wanted to upgrade the RAM in my PC and noticed prices were unusually high. Digging into why led to a
much bigger story: the AI boom is pulling memory-chip capacity towards HBM for AI accelerators, which
squeezes supply of ordinary DRAM and pushes up the price of the RAM in a normal PC.

This dashboard follows that chain from AI spending to memory prices to memory-maker profits, and asks
one question:

> **Is AI creating a structural memory bottleneck, or is this just another semiconductor cycle?**

### How to read it
- **Home**: the story in plain English, start here.
- **RAM Prices**: real shop prices for DDR4 and DDR5 kits, checked daily.
- **Overview**: the headline numbers and an evidence board that updates with the data.
- **Memory Market**: DRAM contract prices, industry revenue, market share, concentration (HHI) and HBM.
- **Companies**: returns, volatility, Sharpe, drawdowns, beta and margins for six companies.
- **AI Supply Chain**: hyperscaler capex, each link indexed together, and correlation before and after ChatGPT.
- **CXMT**: China's challenger, the main supply-side risk to the "structural" view.
- **Research Lab**: cycle detection, lead-lag tests, relative strength and a free two-ticker explorer.
"""
    )
with b:
    st.markdown(
        """
### Method notes
- **Weekly returns** for cross-market statistics. Seoul closes before New York opens, so daily
  correlations between Korean and US stocks are biased down.
- **Cycle detection** uses a zig-zag filter (default 40% swings) on weekly prices, so cycle dates
  come from the data rather than being picked by hand.
- **No dual axes.** Different units are indexed to a common base or kept on separate charts.
- **Margins, not raw revenue,** for cross-company comparison. Samsung and SK hynix report in KRW,
  TSMC in TWD. Samsung's figures are group-wide, not memory-only.
- **Currency.** Korean and Chinese listings are converted to USD at daily FX rates. If an FX rate
  is missing, that stock is dropped rather than shown in the wrong currency.

### Limits
- DRAM contract prices are TrendForce *ranges*, mostly forecasts made at the start of each quarter.
- Market-share data comes from research-firm press releases, which differ by a point or two.
- CXMT capacity figures are estimates, marked low confidence.
"""
    )

st.subheader("Data sources")
live = pd.DataFrame([
    ["Stock prices, financials, capex", "Yahoo Finance (yfinance)", "Every 5 min for prices, daily for statements"],
    ["Live price strip", "Yahoo Finance", "Every 60 seconds, on screen"],
    ["Semiconductor producer prices", "FRED (St. Louis Fed)", "Daily check, monthly data"],
    ["Shop prices for RAM kits", "UK retailer product pages (web scraper)", "Daily, plus on-demand checks"],
], columns=["Data", "Source", "Refresh"])
st.dataframe(live, hide_index=True, width="stretch")

rows = []
for f in sorted(CURATED_DIR.glob("*.csv")):
    df = pd.read_csv(f)
    conf = df["confidence"].value_counts().to_dict() if "confidence" in df else {}
    rows.append({"File": f.name, "Rows": len(df), "Sources": df["source"].nunique() if "source" in df else 0,
                 "Confidence": ", ".join(f"{v} {k}" for k, v in conf.items())})
st.markdown("**Curated datasets** (hand-maintained, every row has a source and a confidence rating):")
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
with st.expander("Update status of curated files"):
    st.dataframe(curated.freshness(), hide_index=True, width="stretch")

st.divider()
st.caption("Built with Python, pandas, NumPy, Plotly and Streamlit. For research and education. "
           "Not investment advice.")
