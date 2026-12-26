"""Companies: returns, risk and financials for the six core names."""
import pandas as pd
import streamlit as st

from tracker import analytics as an, charts
from tracker.config import COMPANIES
from tracker.ui import plain_english, date_range_picker, load_company_prices, load_financials, load_revenue, missing, page_setup

page_setup("Companies", "Are memory makers outperforming, and are they benefiting financially?", kicker="Dashboard")
plain_english("how the shares of the six key companies have performed. <b>Volatility</b> is how much a share price swings; <b>drawdown</b> is how far it fell from its peak; <b>Sharpe</b> is return per unit of risk (higher is better).")

prices = load_company_prices()
if prices.empty:
    missing("Price data")
    st.stop()

names = list(COMPANIES)
c1, c2 = st.columns([2, 3])
with c1:
    start = date_range_picker("co_range", "3Y")
with c2:
    picked = st.multiselect("Companies", names, default=names, key="co_pick") or names

px = prices.loc[prices.index >= start]
cos = px[picked].ffill()

# ------------------------------------------------------------------ performance
st.subheader("Share price performance")
st.plotly_chart(charts.line(an.rebase(cos), y_title="Rebased = 100 (log)", hover_format=",.0f",
                            log_y=True, baseline=100), width="stretch")

# ------------------------------------------------------------------ scorecard
st.subheader("Scorecard")
sc = an.scorecard(cos, px["S&P 500"]).astype(float).dropna(axis=1, how="all")  # e.g. no 3Y column on a 1Y range
fmt = {c: "{:+.0%}" for c in ["1M", "6M", "1Y", "3Y", "CAGR"]} | {
    "Volatility": "{:.0%}", "Sharpe": "{:.2f}", "Max drawdown": "{:.0%}", "Beta vs S&P": "{:.2f}"}
st.dataframe(sc.style.format({k: v for k, v in fmt.items() if k in sc}, na_rep="–"), width="stretch")
st.caption("Computed over the selected range from daily USD closes. Sharpe assumes a 0% risk-free rate. "
           "Beta uses weekly returns against the S&P 500.")

# ------------------------------------------------------------------ risk
a, b = st.columns(2, gap="large")
with a:
    st.plotly_chart(charts.line(an.rolling_vol(cos).dropna(how="all"), "Rolling 3-month volatility (annualised)",
                                None, ".0%", y_format=".0%"), width="stretch")
with b:
    dd = cos.apply(an.drawdown)
    st.plotly_chart(charts.line(dd, "Drawdown from peak", None, ".0%", y_format=".0%"), width="stretch")

# ------------------------------------------------------------------ financials
st.subheader("Margins: who is making money?")
st.caption("Margins are currency-neutral, so USD, KRW and TWD reporters compare fairly. "
           "Samsung's figures are group-wide, not memory-only.")
metric = st.segmented_control("Margin", ["gross_margin", "operating_margin", "net_margin"],
                              format_func=lambda m: m.replace("_", " ").title(),
                              default="operating_margin", key="co_margin") or "operating_margin"
m = pd.DataFrame({n: load_financials(COMPANIES[n]).get(metric, pd.Series(dtype=float)) for n in picked})
if m.dropna(how="all").empty:
    missing("Quarterly financials")
else:
    st.plotly_chart(charts.line(m.dropna(how="all"), None, None, ".0%", height=360, y_format=".0%"), width="stretch")
    st.caption("Yahoo Finance quarterly income statements (usually the last ~5 quarters).")

# ------------------------------------------------------------------ revenue history
st.subheader("Revenue: Nvidia Data Center vs Micron")
rev = load_revenue()
wide = rev.pivot_table(index="period_end", columns="company", values="value_usd_bn").sort_index()
fig = charts.line(wide, None, "US$ bn per quarter", ",.1f")  # each line uses its own fiscal dates
fig.update_traces(mode="lines+markers", marker=dict(size=6))
st.plotly_chart(fig, width="stretch")
st.caption("From company results releases (curated, newest Micron quarters auto-appended from Yahoo). "
           "Fiscal quarters end on different dates, so points don't line up exactly.")
