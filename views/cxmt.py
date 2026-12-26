"""CXMT: China's DRAM challenger, and the supply-side test of the 'structural' thesis."""
import pandas as pd
import streamlit as st

from tracker import analytics as an, charts, curated
from tracker.config import COMPANIES, CXMT_TICKER
from tracker.ui import plain_english, data_note, load_prices, missing, page_setup

page_setup("CXMT", "How quickly is CXMT gaining share, and could it end the shortage?", kicker="Dashboard")
plain_english("CXMT is China's biggest memory chipmaker. If it keeps growing, extra supply could push memory prices back down, which is why it matters for whether high prices last.")

sc = curated.cxmt_share_capacity()
shr = sc[sc["metric"] == "DRAM revenue share"].set_index("period")["value"]
counter = shr[~sc.loc[sc["metric"] == "DRAM revenue share", "confidence"].eq("low").values]

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"DRAM share, {counter.index[-1]}", f"{counter.iloc[-1]:.0f}%",
          f"{counter.iloc[-1] - counter.iloc[0]:+.0f} pts since {counter.index[0]}", border=True)
c2.metric("Listing", "Shanghai STAR", "27 Jul 2026 · 688825", delta_color="off", delta_arrow="off", border=True)
gap = curated.cxmt_tech_gap()
c3.metric("Tech gap vs leader", f"~{gap['gap_years'].mean():.0f} years", "DDR5 and HBM3E launch dates",
          delta_color="off", delta_arrow="off", border=True)
cap = sc[sc["metric"] == "Wafer capacity"].set_index("period")["value"]
c4.metric("Capacity (estimate)", f"~{cap.iloc[-1]:.0f}k wafers/mo", "low-confidence estimate",
          delta_color="off", delta_arrow="off", border=True)

# ------------------------------------------------------------------ share
a, b = st.columns([3, 2], gap="large")
with a:
    st.subheader("Market share")
    fig = charts.bars(counter, None, "%", ".0f", color=["#e34948"] * len(counter), horizontal=False, height=340)
    fig.update_yaxes(title="% of DRAM revenue")
    st.plotly_chart(fig, width="stretch")
    st.caption("Counterpoint Research quarterly tracker. TrendForce's estimates are slightly lower "
               "(7.6% in 1Q26, 9.5% in 2Q26).")
with b:
    st.subheader("Share price since listing")
    tickers = (CXMT_TICKER, COMPANIES["Micron"], COMPANIES["SK hynix"], COMPANIES["Samsung"])
    px = load_prices(tickers, "2026-07-01")
    if px.empty or CXMT_TICKER not in px:
        missing("CXMT price data")
    else:
        px = px.rename(columns={CXMT_TICKER: "CXMT", COMPANIES["Micron"]: "Micron",
                                COMPANIES["SK hynix"]: "SK hynix", COMPANIES["Samsung"]: "Samsung"})
        px = px[px.index >= px["CXMT"].first_valid_index()].ffill()
        st.plotly_chart(charts.line(an.rebase(px), None, "Rebased = 100 at listing", ",.0f", baseline=100,
                                    height=340), width="stretch")
        st.caption("USD. Rebased to CXMT's first close, so the 27 Jul listing-day pop isn't included.")

# ------------------------------------------------------------------ tech and timeline
a, b = st.columns(2, gap="large")
with a:
    st.subheader("Technology gap")
    g = gap.rename(columns={"product": "Product", "leader": "Leader", "leader_year": "Leader year",
                            "cxmt_year": "CXMT year", "gap_years": "Gap (years)"})
    st.dataframe(g[["Product", "Leader", "Leader year", "CXMT year", "Gap (years)"]], hide_index=True, width="stretch")
    st.caption("Years of first volume production/shipment. CXMT's HBM3E is low-rate risk production, "
               "not volume supply to an accelerator maker.")
    st.subheader("Capacity")
    capd = sc[sc["metric"].str.startswith("Wafer capacity")][["period", "metric", "value", "unit", "confidence"]]
    st.dataframe(capd, hide_index=True, width="stretch")
with b:
    st.subheader("Timeline")
    tl = curated.cxmt_timeline().sort_values("date", ascending=False)
    for _, r in tl.iterrows():
        st.markdown(f"**{r['date']:%d %b %Y}** · {r['event']}  \n"
                    f"<span style='opacity:.6;font-size:.85em'>{r['category']} · {r['source']}</span>",
                    unsafe_allow_html=True)

# ------------------------------------------------------------------ what would change the thesis
st.subheader("Signals that would change the thesis")
st.markdown(
    """
| Signal | Points to **cyclical** (shortage ends) | Points to **structural** |
|---|---|---|
| CXMT share | Keeps climbing past ~12-15% | Stalls near 10% |
| CXMT HBM | Qualified at a major accelerator maker | Stays in risk production |
| Export controls | Loosened, or tools still reach CXMT | Tightened on DUV tools and HBM |
| DRAM contract prices | Quarterly gains turn negative | Keep rising, even if more slowly |
"""
)
data_note(pd.concat([sc, curated.cxmt_timeline()], ignore_index=True), "CXMT sources")
