"""Overview: headline numbers, the transmission chain, and the evidence so far."""
import pandas as pd
import streamlit as st

from tracker import analytics as an, charts, curated
from tracker.config import AI_COMPUTE, CHATGPT_LAUNCH as CHATGPT, MEMORY_MAKERS
from tracker.ui import plain_english, data_note, fmt_pct, load_company_prices, load_revenue, missing, page_setup

page_setup(
    "Market overview",
    "Is AI creating a structural memory bottleneck, or is this just another semiconductor cycle?",
    kicker="Overview",
)
plain_english("the key numbers in one place. Green dots in <b>Evidence so far</b> mean the data currently supports that statement. Charts are interactive: hover for values, click legend items to hide lines.")

prices = load_company_prices()
dram = curated.dram_contract_prices()
rev = load_revenue()
nv = rev.query("company == 'Nvidia'").set_index("period_end")["value_usd_bn"]
mu = rev.query("company == 'Micron'").set_index("period_end")["value_usd_bn"]
share = curated.dram_market_share()
hbm = curated.hbm_market_share()

# ------------------------------------------------------------------ headline KPIs
c1, c2, c3, c4 = st.columns(4)
if not prices.empty:
    since = prices[prices.index >= CHATGPT]
    mem = an.rebase(since[MEMORY_MAKERS].ffill()).mean(axis=1)
    sox = since["PHLX Semiconductor (SOX)"].dropna()
    c1.metric("Memory basket since ChatGPT", fmt_pct(mem.iloc[-1] / 100 - 1, 0),
              f"{(mem.iloc[-1] / 100) / (sox.iloc[-1] / sox.iloc[0]) - 1:+.0%} vs SOX", border=True,
              chart_data=mem.resample("W-FRI").last().dropna().round(1).tolist(),
              help="Equal-weight Micron, SK hynix, Samsung in USD since 30 Nov 2022, vs the PHLX Semiconductor index.")
else:
    c1.metric("Memory basket since ChatGPT", "–", border=True)
last = dram.iloc[-1]
c2.metric(f"DRAM price {last['quarter']} ({last['status']})",
          f"{last['low_pct']:+.0f}% to {last['high_pct']:+.0f}%",
          f"{dram['index_mid'].iloc[-1] / 100 - 1:+.0%} since {dram['quarter'].iloc[0]}", border=True,
          chart_data=dram["index_mid"].round(1).tolist(), chart_type="area",
          help="Conventional DRAM contract price change vs prior quarter (TrendForce). Delta: cumulative rise "
               "chained from range midpoints.")
c3.metric(f"Nvidia Data Center ({nv.index[-1]:%b %Y} qtr)", f"${nv.iloc[-1]:.1f}bn",
          f"{nv.iloc[-1] / nv.iloc[-5] - 1:+.0%} YoY", border=True, chart_data=nv.tail(12).tolist(), chart_type="bar")
c4.metric(f"Micron revenue ({mu.index[-1]:%b %Y} qtr)", f"${mu.iloc[-1]:.1f}bn",
          f"{mu.iloc[-1] / mu.iloc[-5] - 1:+.0%} YoY", border=True, chart_data=mu.tail(12).tolist(), chart_type="bar")

# ------------------------------------------------------------------ the chain
st.subheader("The transmission chain")
st.graphviz_chart("""
digraph {
  rankdir=LR; bgcolor="transparent"; nodesep=0.35; ranksep=0.35;
  node [shape=box, style="rounded,filled", fillcolor="#eef4fc", color="#2a78d6",
        fontname="Helvetica", fontsize=15, margin="0.22,0.12"];
  edge [color="#8a8984", arrowsize=0.8];
  a [label="AI demand"];
  b [label="Data-centre\\ncapex"];
  c [label="GPUs /\\naccelerators"];
  d [label="HBM"];
  e [label="Wafers diverted\\nfrom DRAM"];
  f [label="DRAM / RAM\\nprices"];
  g [label="Memory-maker\\nprofits"];
  a -> b -> c -> d -> e -> f -> g;
  h [label="CXMT capacity\\n(new supply)", fillcolor="#fdeeee", color="#e34948"];
  h -> f [style=dashed, color="#e34948"];
}""")
left, right = st.columns(2, gap="large")
left.markdown(
    "**Why RAM got expensive.** HBM stacks 8-16 DRAM dies and uses roughly **3x the wafer area per bit** of "
    "standard DRAM (industry estimates). Every wafer that becomes HBM for an AI accelerator is a wafer that "
    "doesn't become DDR5 for a PC."
)
right.markdown(
    "**Bottleneck or cycle?** Memory has always been violently cyclical. The test is whether AI demand keeps "
    "absorbing capacity *through* the next supply wave, which includes China's CXMT. Trace each link in the "
    "sidebar pages, then test the hypotheses in **Research Lab**."
)

# ------------------------------------------------------------------ evidence board
st.subheader("Evidence so far")
st.caption("Each signal is computed from the data in this app and updates as it does. It is a reading of the data, not a forecast.")
latest_q, first_q = share["quarter"].max(), share["quarter"].min()
cx = share[share["company"] == "CXMT"].set_index("quarter")["share_pct"]
hhi_now = an.hhi(share[(share["quarter"] == latest_q) & (share["company"] != "Others")]["share_pct"])
signals = [
    ("DRAM prices still rising", last["mid_pct"] > 0,
     f"{last['quarter']} contract prices {last['low_pct']:+.0f}% to {last['high_pct']:+.0f}% QoQ, "
     f"after {dram.iloc[-2]['mid_pct']:+.0f}% the quarter before. Gains are slowing."),
    ("AI demand still accelerating", nv.iloc[-1] / nv.iloc[-5] - 1 > 0.5,
     f"Nvidia Data Center revenue {nv.iloc[-1] / nv.iloc[-5] - 1:+.0%} YoY."),
    ("Memory makers capturing the profit", mu.iloc[-1] / mu.iloc[-5] - 1 > 0.5,
     f"Micron revenue {mu.iloc[-1] / mu.iloc[-5] - 1:+.0%} YoY."),
    ("New supply arriving (cyclical risk)", cx.iloc[-1] > cx.iloc[0],
     f"CXMT share {cx.iloc[0]:.0f}% ({first_q}) to {cx.iloc[-1]:.0f}% ({latest_q})."),
    ("Market still concentrated", hhi_now > 2500,
     f"DRAM HHI {hhi_now:,.0f} in {latest_q} (above 2,500 = highly concentrated)."),
]
cols = st.columns(len(signals))
for col, (name, on, detail) in zip(cols, signals):
    with col.container(border=True):
        st.markdown(f"{'🟢' if on else '⚪'} **{name}**")
        st.caption(detail)

# ------------------------------------------------------------------ performance since ChatGPT
st.subheader("Stock performance since ChatGPT")
if prices.empty:
    missing("Price data")
else:
    cols = MEMORY_MAKERS + AI_COMPUTE + ["PHLX Semiconductor (SOX)"]
    reb = an.rebase(prices.loc[prices.index >= CHATGPT, cols].ffill())
    fig = charts.line(reb, y_title="Index (30 Nov 2022 = 100, log scale)", hover_format=",.0f",
                      log_y=True, baseline=100, height=460)
    fig = charts.add_events(fig, curated.industry_timeline(), start=CHATGPT)
    st.plotly_chart(fig, width="stretch")
    st.caption("USD, rebased to 100. Log scale, so equal percentage moves look equal. "
               "Red triangles mark industry events (hover for detail).")

# ------------------------------------------------------------------ share snapshot
st.subheader("Who supplies the bottleneck?")
a, b = st.columns(2, gap="large")
with a:
    s = share[share["quarter"] == latest_q].set_index("company")["share_pct"].sort_values()
    st.plotly_chart(charts.bars(s, f"DRAM revenue share, {latest_q}", "%", ".0f"), width="stretch")
with b:
    hq = hbm["period"].max()
    s = hbm[hbm["period"] == hq].set_index("company")["share_pct"].sort_values()
    st.plotly_chart(charts.bars(s, f"HBM revenue share, {hq}", "%", ".0f"), width="stretch")
data_note(pd.concat([share, hbm], ignore_index=True), "Market-share sources")

st.divider()
st.caption("Live data: Yahoo Finance (prices, financials, capex) and FRED (producer prices). Curated data "
           "(contract prices, market share, HBM, CXMT, revenue history) is in `data/curated/*.csv` with a "
           "source and confidence for every row. For research and education. Not investment advice.")
