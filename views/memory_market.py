"""Memory Market: are DRAM prices rising, who has share, and how concentrated is it?"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tracker import analytics as an, charts, curated
from tracker.config import FRED_SERIES
from tracker.ui import plain_english, data_note, load_fred, missing, page_setup

page_setup("Memory Market", "Are memory prices actually rising, and who controls supply?", kicker="Dashboard")
plain_english("this page shows the price PC and phone makers pay for memory chips (the <b>contract price</b>), how big the market is, and who sells the chips. A higher concentration score means a few companies control most of the supply.")

dram = curated.dram_contract_prices()
rev = curated.dram_industry_revenue()
share = curated.dram_market_share()
tf = curated.dram_market_share_trendforce()
hbm = curated.hbm_market_share()

# ------------------------------------------------------------------ contract prices
st.subheader("DRAM contract prices")
left, right = st.columns([3, 2], gap="large")
with left:
    base_q = (pd.Period(dram["quarter"].iloc[0], "Q") - 1).strftime("%YQ%q")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=dram["quarter"], y=dram["index_high"], mode="lines", line=dict(width=0),
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=dram["quarter"], y=dram["index_low"], mode="lines", line=dict(width=0),
                             fill="tonexty", fillcolor="rgba(235,104,52,.18)", name="Low-high range",
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=dram["quarter"], y=dram["index_mid"], mode="lines+markers", name="Midpoint",
                             line=dict(width=2.5, color="#eb6834"),
                             marker=dict(size=8, symbol=["circle" if s == "reported" else "circle-open"
                                                         for s in dram["status"]]),
                             customdata=dram[["low_pct", "high_pct", "status"]],
                             hovertemplate="Index %{y:,.0f}<br>QoQ %{customdata[0]:+.0f}% to %{customdata[1]:+.0f}%"
                                           " (%{customdata[2]})<extra></extra>"))
    st.plotly_chart(charts.style(fig, f"Conventional DRAM contract price index ({base_q} = 100)", "Index"),
                    width="stretch")
    st.caption("Chained from TrendForce's quarterly % change ranges. Filled markers are reported figures, "
               "hollow ones forecasts. The shaded band compounds the low and high ends of each range.")
with right:
    st.metric("Cumulative rise (midpoint)", f"{dram['index_mid'].iloc[-1] / 100 - 1:+.0%}",
              f"since {base_q}", delta_color="off", delta_arrow="off", border=True)
    tbl = dram[["quarter", "low_pct", "high_pct", "status"]].rename(
        columns={"quarter": "Quarter", "low_pct": "Low %", "high_pct": "High %", "status": "Status"})
    st.dataframe(tbl.iloc[::-1], hide_index=True, width="stretch")
data_note(dram, "Contract-price sources")

# ------------------------------------------------------------------ industry revenue
st.subheader("DRAM industry revenue")
r = rev.set_index("quarter")["revenue_usd_bn"]
fig = charts.bars(r, None, "", ",.1f", color=["#2a78d6"] * len(r), horizontal=False, height=340)
fig.update_yaxes(title="US$ bn")
st.plotly_chart(fig, width="stretch")
st.caption(f"Revenue grew {r.iloc[-1] / r.iloc[0]:.1f}x from {r.index[0]} to {r.index[-1]}. "
           "Higher prices, not just volume, did most of the work.")
data_note(rev, "Revenue sources")

# ------------------------------------------------------------------ market share
st.subheader("DRAM market share and concentration")
src = st.segmented_control("Source", ["Counterpoint (incl. CXMT)", "TrendForce (big three)"],
                           default="Counterpoint (incl. CXMT)", key="mm_src") or "Counterpoint (incl. CXMT)"
a, b = st.columns([3, 2], gap="large")
with a:
    if src.startswith("Counterpoint"):
        d, order = share, ["Samsung", "SK hynix", "Micron", "CXMT", "Nanya", "Others"]
    else:
        d, order = tf, ["Samsung", "SK hynix", "Micron", "CXMT"]
    order = [o for o in order if o in set(d["company"])]
    st.plotly_chart(charts.stacked_share(d, "quarter", "company", "share_pct", "Revenue share by quarter", order),
                    width="stretch")
with b:
    hhi = share[share["company"] != "Others"].groupby("quarter")["share_pct"].apply(an.hhi)
    fig = charts.line(hhi.to_frame("HHI"), "Herfindahl-Hirschman index", "HHI", ",.0f", height=300)
    fig.add_hline(y=2500, line=dict(dash="dot", color="#e34948"),
                  annotation_text="Highly concentrated (2,500)", annotation_position="bottom right")
    st.plotly_chart(fig, width="stretch")
    top3 = share[share["company"].isin(["Samsung", "SK hynix", "Micron"])].groupby("quarter")["share_pct"].sum()
    st.metric(f"Big-three share, {top3.index[-1]}", f"{top3.iloc[-1]:.0f}%",
              f"{top3.iloc[-1] - top3.iloc[0]:+.0f} pts since {top3.index[0]}", delta_color="off", border=True)
data_note(pd.concat([share, tf], ignore_index=True), "Market-share sources")

# ------------------------------------------------------------------ HBM
st.subheader("HBM: the AI-specific memory")
a, b = st.columns([3, 2], gap="large")
with a:
    st.plotly_chart(charts.stacked_share(hbm, "period", "company", "share_pct", "HBM revenue share",
                                         ["SK hynix", "Samsung", "Micron"]), width="stretch")
with b:
    st.markdown(
        """
**What to look for.** SK hynix built an early lead as Nvidia's main HBM3/HBM3E
supplier. Samsung's share recovered through 2026 as its HBM4 ramped.

HBM matters for *conventional* DRAM prices because it competes for the same
wafers: the more of the market moves to HBM, the tighter DDR5 and LPDDR supply
gets.
"""
    )
data_note(hbm, "HBM sources")

# ------------------------------------------------------------------ FRED
st.subheader("US producer prices for semiconductors (FRED)")
ppi = pd.DataFrame({name: load_fred(sid) for sid, name in FRED_SERIES.items()})
if ppi.dropna(how="all").empty:
    missing("FRED producer price data")
else:
    ppi = ppi[ppi.index >= "2015-01-01"].dropna(how="all")
    st.plotly_chart(charts.line(an.rebase(ppi), "Rebased to 100 in Jan 2015", "Index", ",.1f"), width="stretch")
    st.caption("A broad official price series, much smoother than memory contract prices. Useful as a sanity check, "
               "not as a DRAM price measure.")
