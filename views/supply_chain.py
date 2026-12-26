"""AI Supply Chain: does AI spending flow through to memory?"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tracker import analytics as an, charts, curated
from tracker.config import CHATGPT_LAUNCH, COMPANIES, HYPERSCALERS
from tracker.ui import plain_english, data_note, load_capex, load_prices, load_revenue, missing, page_setup

page_setup("AI Supply Chain", "Is AI demand correlated with memory demand?", kicker="Dashboard")
plain_english("follow the money: tech giants spend on data centres, Nvidia sells AI chips, and memory makers sell more (and pricier) memory. If the lines rise together, AI spending is flowing through to memory.")

# ------------------------------------------------------------------ capex
st.subheader("1 · Hyperscaler capex: the money going in")
capex = pd.DataFrame({n: load_capex(t) / 1e9 for n, t in HYPERSCALERS.items()}).dropna(how="all")
if capex.empty:
    missing("Capex data")
else:
    capex.index = capex.index.to_period("Q").strftime("%YQ%q")
    capex = capex.groupby(level=0).sum(min_count=1).dropna()  # keep quarters all four have reported
    fig = go.Figure([go.Bar(x=capex.index, y=capex[c], name=c, marker_color=charts.color_for(c))
                     for c in capex.columns])
    fig.update_layout(barmode="stack")
    st.plotly_chart(charts.style(fig, "Quarterly capital expenditure", "US$ bn"), width="stretch")
    st.caption("Yahoo Finance cash-flow statements (recent quarters). Capex covers all data-centre spending, not only AI.")

# ------------------------------------------------------------------ chain index
st.subheader("2 · Each link, indexed to the same start")
rev = load_revenue()
nv = rev.query("company == 'Nvidia'").set_index("period_end")["value_usd_bn"]
mu = rev.query("company == 'Micron'").set_index("period_end")["value_usd_bn"]
dram = curated.dram_contract_prices().set_index("date")["index_mid"]
q = lambda s: s.groupby(s.index.to_period("Q")).last()  # align fiscal quarters to calendar quarters
chain = pd.DataFrame({
    "Nvidia Data Center revenue": q(nv),
    "Micron revenue": q(mu),
    "DRAM contract price index": q(dram),
})
chain = chain.sort_index()
start = chain.dropna().index.min()  # first quarter all three core series share
if not capex.empty:
    cap = capex.sum(axis=1)
    cap.index = pd.PeriodIndex(cap.index, freq="Q")
    if start in cap.index:  # only add capex if it covers the same base quarter
        chain["Hyperscaler capex (4 cos.)"] = cap
chain = chain[chain.index >= start]
reb = an.rebase(chain)
reb.index = reb.index.strftime("%YQ%q")
st.plotly_chart(charts.line(reb, f"Rebased to 100 in {start.strftime('%YQ%q')}", "Index", ",.0f", log_y=True),
                width="stretch")
st.caption("Different units (dollars, a price index) are never put on the same axis. Each series is rebased to 100 "
           "in the first quarter all of them share. Log scale.")

# ------------------------------------------------------------------ correlation
st.subheader("3 · Did AI change how these stocks move together?")
names = COMPANIES | HYPERSCALERS
px = load_prices(tuple(names.values()), "2019-01-01")
if px.empty:
    missing("Price data")
else:
    px = px.rename(columns={v: k for k, v in names.items()})
    wk = an.to_weekly_returns(px)
    before, after = wk[wk.index < CHATGPT_LAUNCH], wk[wk.index >= CHATGPT_LAUNCH]
    a, b = st.columns(2, gap="large")
    cols = list(COMPANIES)
    a.plotly_chart(charts.heatmap(before[cols].corr(), "Weekly return correlation, before ChatGPT"), width="stretch")
    b.plotly_chart(charts.heatmap(after[cols].corr(), "Since ChatGPT"), width="stretch")
    d = (after[cols].corr() - before[cols].corr())
    mn = d.loc[["Micron", "SK hynix", "Samsung"], "Nvidia"]
    st.caption("Change in correlation with Nvidia since ChatGPT: "
               + ", ".join(f"{k} {v:+.2f}" for k, v in mn.items())
               + ". Weekly returns, because Seoul closes before New York opens.")
data_note(rev, "Revenue sources")
