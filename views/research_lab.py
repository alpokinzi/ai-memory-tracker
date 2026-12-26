"""Research Lab: test the 'structural vs cyclical' question directly."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tracker import analytics as an, charts, curated
from tracker.config import COMPANIES, MEMORY_MAKERS
from tracker.ui import plain_english, load_company_prices, load_prices, missing, page_setup

page_setup("Research Lab", "Hypotheses you can test with the data in this app.", kicker="Analysis")
plain_english("each tab tests one idea with the data. For example, the first tab finds every past boom and bust in memory stocks and compares them with today's run.")

prices = load_company_prices()
q1, q2, q3, q4, q5 = st.tabs([
    "1 · Is this upcycle different?",
    "2 · Is memory tied to Nvidia?",
    "3 · Outperforming semis?",
    "4 · Do stocks lead DRAM prices?",
    "5 · Free explorer",
])

# ================================================================== Q1 cycles
with q1:
    st.markdown("**Hypothesis:** if AI demand is structural, the current upswing should be longer and larger "
                "than past memory upcycles.")
    c1, c2 = st.columns([1, 2])
    with c1:
        who = st.selectbox("Stock", MEMORY_MAKERS, key="q1_who")
        thr = st.slider("Swing threshold", 0.25, 0.6, 0.4, 0.05, format="%.2f", key="q1_thr",
                        help="Minimum move that counts as a new cycle leg (zig-zag filter).")
    long = load_prices((COMPANIES[who],), "2000-01-01")
    s = long.iloc[:, 0].dropna().resample("W-FRI").last().dropna() if not long.empty else pd.Series(dtype=float)
    if s.empty:
        missing("Long price history")
    else:
        piv = an.zigzag_pivots(s, thr)
        fig = go.Figure(go.Scatter(x=s.index, y=s.values, mode="lines", name=who,
                                   line=dict(width=2, color=charts.color_for(who)), hovertemplate="$%{y:,.2f}"))
        for kind, sym, col in [("peak", "triangle-down", "#e34948"), ("trough", "triangle-up", "#1baf7a")]:
            p = piv[piv["kind"].str.startswith(kind)]
            fig.add_trace(go.Scatter(x=p["date"], y=p["price"], mode="markers", name=kind.title() + "s",
                                     marker=dict(symbol=sym, size=11, color=col, line=dict(width=1.5, color="white")),
                                     hovertemplate="%{x|%b %Y}: $%{y:,.2f}<extra>" + kind + "</extra>"))
        charts.log_axis(fig, s)
        with c2:
            st.plotly_chart(charts.style(fig, f"{who}: weekly price with detected cycle turns", "USD (log)"),
                            width="stretch")
        cyc = an.cycle_table(piv)
        if not cyc.empty:
            a, b = st.columns([2, 3], gap="large")
            with a:
                show = cyc.assign(gain=cyc["gain"].map("{:+.0%}".format), ongoing=cyc["ongoing"].map({True: "now", False: ""}),
                                  start=cyc["start"].dt.strftime("%b %Y"), end=cyc["end"].dt.strftime("%b %Y"))
                st.dataframe(show.rename(columns=str.title), hide_index=True, width="stretch")
            with b:
                ov = an.upcycle_overlay(s, piv)
                # current cycle plus the five biggest past ones, to keep the chart readable
                past_cols = list(ov.columns[:-1]) if cyc.iloc[-1]["ongoing"] else list(ov.columns)
                top = cyc.iloc[:len(past_cols)].assign(col=past_cols).nlargest(5, "gain")["col"].tolist()
                ov = ov[[c for c in ov.columns if c in top or c.endswith("(now)")]]
                st.plotly_chart(charts.line(ov, "Biggest upcycles vs now, from each trough", "Trough = 100 (log)", ",.0f",
                                            log_y=True, baseline=100, height=360).update_xaxes(title="Weeks since trough"),
                                width="stretch")
            now = cyc.iloc[-1]
            past = cyc.iloc[:-1] if now["ongoing"] else cyc
            if now["ongoing"] and len(past):
                st.info(f"The current upswing is {now['months']:.0f} months old with a {now['gain']:+.0%} gain. "
                        f"Past upcycles averaged {past['months'].mean():.0f} months and {past['gain'].mean():+.0%}.")
        if who != "Micron":
            st.caption("Korean listings are converted to USD at daily KRW rates.")

# ================================================================== Q2 Nvidia link
with q2:
    st.markdown("**Hypothesis:** if memory is now an AI play, memory stocks should move more closely with Nvidia "
                "than they used to, and may react to it with a lag.")
    if prices.empty:
        missing("Price data")
    else:
        who = st.selectbox("Memory stock", MEMORY_MAKERS, key="q2_who")
        win = st.slider("Rolling window (weeks)", 13, 104, 52, key="q2_win")
        rc = an.rolling_corr(prices[who], prices["Nvidia"], win).dropna()
        fig = charts.line(rc.to_frame(f"{who} vs Nvidia"), f"Rolling {win}-week correlation of weekly returns",
                          "Correlation", ".2f", baseline=0)
        st.plotly_chart(charts.add_events(fig, curated.industry_timeline(), rc.index.min()), width="stretch")
        ll = an.lead_lag(prices[who], prices["Nvidia"], 8)
        fig = charts.bars(ll, None, "", ".2f", color=["#2a78d6" if k != 0 else "#eb6834" for k in ll.index],
                          horizontal=False, height=300)
        fig.update_xaxes(title=f"Lag k (weeks): {who} today vs Nvidia k weeks later")
        st.plotly_chart(fig, width="stretch")
        st.caption("A bar that stands out at k > 0 would mean the memory stock tends to move first; at k < 0, Nvidia "
                   "moves first. Bars near zero away from k = 0 mean no reliable lead or lag.")

# ================================================================== Q3 relative strength
with q3:
    st.markdown("**Hypothesis:** if memory has become the bottleneck, memory makers should outperform the "
                "semiconductor sector as a whole.")
    if prices.empty:
        missing("Price data")
    else:
        start = pd.Timestamp(st.date_input("From", pd.Timestamp("2022-11-30"), key="q3_start"))
        px = prices[prices.index >= start].ffill()
        rs = px[MEMORY_MAKERS + ["Nvidia"]].div(px["PHLX Semiconductor (SOX)"], axis=0)
        st.plotly_chart(charts.line(an.rebase(rs), "Relative strength vs SOX (rising = outperforming)",
                                    "Ratio, rebased = 100", ",.0f", log_y=True, baseline=100), width="stretch")

# ================================================================== Q4 stocks vs DRAM prices
with q4:
    st.markdown("**Hypothesis:** markets are forward-looking, so memory stocks should move before DRAM contract prices.")
    dram = curated.dram_contract_prices().set_index("date")
    if prices.empty:
        missing("Price data")
    else:
        basket = an.rebase(prices[MEMORY_MAKERS].ffill().dropna()).mean(axis=1)
        qret = basket.resample("QE").last().pct_change() * 100
        qret.index = qret.index.normalize()
        both = pd.DataFrame({"Memory basket (stock return %)": qret, "DRAM contract price (QoQ mid %)": dram["mid_pct"]}).dropna()
        both.index = both.index.to_period("Q").strftime("%YQ%q")
        fig = go.Figure([go.Bar(x=both.index, y=both[c], name=c, marker_color=col)
                         for c, col in zip(both.columns, ["#2a78d6", "#eb6834"])])
        st.plotly_chart(charts.style(fig, "Quarterly change: stocks vs DRAM contract prices", "%"), width="stretch")
        lag = pd.DataFrame({"s": qret, "d": dram["mid_pct"].shift(-1)}).dropna()
        same = pd.DataFrame({"s": qret, "d": dram["mid_pct"]}).dropna()
        c1, c2 = st.columns(2)
        c1.metric("Corr: same-quarter DRAM", f"{same.corr().iloc[0, 1]:.2f}" if len(same) > 3 else "–", border=True)
        c2.metric("Corr: next-quarter DRAM", f"{lag.corr().iloc[0, 1]:.2f}" if len(lag) > 3 else "–", border=True)
        st.caption(f"Only {len(same)} overlapping quarters, far too few for statistical confidence. Extend "
                   "`dram_contract_price_qoq.csv` further back from TrendForce's archive to make this robust.")

# ================================================================== Q5 explorer
with q5:
    st.markdown("Compare any two tickers Yahoo Finance knows, e.g. `MU`, `000660.KS`, `NVDA`, `^SOX`, `SMH`, "
                "`WDC`, `SNDK`, `285A.T` (Kioxia).")
    c1, c2, c3 = st.columns(3)
    a = c1.text_input("Ticker A", "MU", key="q5a").strip().upper()
    b = c2.text_input("Ticker B", "NVDA", key="q5b").strip().upper()
    start = c3.date_input("Start", pd.Timestamp("2020-01-01"), key="q5s")
    pair = load_prices(tuple(sorted({a, b})), str(start)) if a and b else pd.DataFrame()
    if pair.empty or a not in pair or b not in pair:
        st.warning("Couldn't load one of those tickers.")
    else:
        pair = pair.ffill()
        st.plotly_chart(charts.line(an.rebase(pair[[a, b]]), "Rebased = 100", "Index (log)", ",.0f",
                                    log_y=True, baseline=100), width="stretch")
        wk = an.to_weekly_returns(pair[[a, b]]).dropna()
        x1, x2, x3 = st.columns(3)
        x1.metric("Weekly return correlation", f"{wk.corr().iloc[0, 1]:.2f}", border=True)
        x2.metric(f"{a} return", f"{pair[a].iloc[-1] / pair[a].dropna().iloc[0] - 1:+.0%}", border=True)
        x3.metric(f"{b} return", f"{pair[b].iloc[-1] / pair[b].dropna().iloc[0] - 1:+.0%}", border=True)
