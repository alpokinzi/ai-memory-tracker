"""RAM Prices: what a normal buyer pays for DDR4 and DDR5 kits at UK retailers, tracked over time."""
import pandas as pd
import streamlit as st

from tracker import charts, curated, retail
from tracker.ui import page_setup, plain_english

page_setup("RAM Prices", "What you'd actually pay for DDR4 and DDR5 at UK retailers, tracked over time.",
           kicker="Dashboard", live=False)
plain_english("this page checks real shop listings for popular RAM kits, keeps every price it finds, and shows "
              "how prices move. DDR5 is the newer, faster generation. DDR4 is older but still widely used. "
              "<b>£/GB</b> (price per gigabyte) lets you compare kits of different sizes fairly.")

h = retail.history()
best = retail.daily_best(h)
status = retail.last_run_status()
cat = retail.load_products()

# ------------------------------------------------------------------ scrape control
last_ts = pd.to_datetime(status["ts_utc"].iloc[0]) if not status.empty else None
mins_since = (pd.Timestamp.now(tz="UTC") - last_ts).total_seconds() / 60 if last_ts is not None else float("inf")
c1, c2 = st.columns([3, 1])
with c1:
    if last_ts is not None:
        ok = (status["status"] == "ok").sum()
        st.caption(f"Last check: {last_ts.tz_convert('Europe/London'):%d %b %Y, %H:%M} UK time · "
                   f"{ok} of {len(status)} listings priced · {cat['product_id'].nunique()} kits across "
                   f"{cat['retailer'].nunique()} retailers")
    else:
        st.caption(f"No checks yet · {cat['product_id'].nunique()} kits across {cat['retailer'].nunique()} retailers")
with c2:
    cooling = mins_since < 10  # be polite to retailers: at most one check every 10 minutes
    if st.button("Check prices now", icon=":material/refresh:", width="stretch", disabled=cooling,
                 help="Checked in the last 10 minutes." if cooling else "Visits each listing once (takes ~1 minute)."):
        bar = st.progress(0.0, "Starting...")
        res = retail.run(progress=lambda i, n, name: bar.progress(i / n, f"Checking {name}"))
        bar.empty()
        st.toast(f"Priced {(res['status'] == 'ok').sum()} of {len(res)} listings")
        st.rerun()

if best.empty:
    st.info("No prices collected yet. Click **Check prices now**, or run `python -m tracker.retail` in the "
            "project folder. A daily automatic check (GitHub Actions) builds the history over time.", icon="🛒")
    st.subheader("Kits being tracked")
    st.dataframe(cat[["name", "generation", "capacity_gb", "speed_mts", "retailer", "url"]], hide_index=True,
                 width="stretch", column_config={
                     "name": "Kit", "generation": "Type", "retailer": "Retailer",
                     "capacity_gb": st.column_config.NumberColumn("Size", format="%d GB"),
                     "speed_mts": st.column_config.NumberColumn("Speed", format="%d MT/s"),
                     "url": st.column_config.LinkColumn("Listing", display_text="Open")})
    st.stop()

# ------------------------------------------------------------------ headline numbers
today = best[best["date"] == best["date"].max()]
gen = today.groupby("generation")["gbp_per_gb"].min()
k1, k2, k3, k4 = st.columns(4)
k1.metric("Cheapest DDR4", f"£{gen.get('DDR4', float('nan')):.2f}/GB", border=True)
k2.metric("Cheapest DDR5", f"£{gen.get('DDR5', float('nan')):.2f}/GB", border=True)
if {"DDR4", "DDR5"} <= set(gen.index):
    k3.metric("DDR5 premium", f"{gen['DDR5'] / gen['DDR4'] - 1:+.0%}", "per GB vs DDR4", delta_color="off",
              delta_arrow="off", border=True)
days = (best["date"].max() - best["date"].min()).days
k4.metric("History", f"{days} days", f"{len(h)} prices recorded", delta_color="off", delta_arrow="off", border=True)

# ------------------------------------------------------------------ signals
BADGE = {"new low": "🟢 New low", "price drop": "🟢 Price drop", "stable": "⚪ Stable",
         "price rise": "🔴 Price rise", "not enough history": "… Collecting"}
sig = retail.signals(best)
dram_now = curated.dram_contract_prices()
cur_q = pd.Timestamp.today().to_period("Q").strftime("%YQ%q")
next_mid = dram_now.loc[dram_now["quarter"] == cur_q, "mid_pct"]
headline, why = retail.market_signal(sig, float(next_mid.iloc[0]) if len(next_mid) else None)

st.subheader("Price-drop signals")
tone = {"Good time to buy": "amt-card-blue"}.get(headline, "amt-card-red" if "rising" in headline.lower() else "amt-card-blue")
st.markdown(f'<div class="amt-card {tone}"><b>{headline}</b><br>{why}</div>', unsafe_allow_html=True)
st.caption("Rule-based reading of the data, not financial advice. A kit counts as a drop when it's 5% or more below "
           "its own 30-day median price, and a new low when it's the cheapest seen since tracking began.")
hot = sig[sig["signal"].isin(["new low", "price drop"]) | sig["below_target"]]
if hot.empty:
    st.info("No price drops right now. Kits that fall 5% below their recent price, or below your target price, "
            "will appear here.", icon="🔔")
else:
    for col, (_, r) in zip(st.columns(min(len(hot), 3)) * 10, hot.sort_values("vs_median").iterrows()):
        with col.container(border=True):
            tag = "🎯 Below your target" if r["below_target"] else BADGE[r["signal"]]
            st.markdown(f"**{tag}**  \n{r['name']}")
            st.metric("Best price", f"£{r['price_gbp']:.2f}", f"{r['vs_median']:+.1%} vs 30-day median",
                      delta_color="inverse")
            st.link_button(f"View at {r['retailer']}", r["url"], width="stretch")

# ------------------------------------------------------------------ table
st.subheader("Best price right now")
ch7, ch30 = retail.change_over(best, 7), retail.change_over(best, 30)
sig_map = sig.set_index("product_id")
tbl = today.assign(change_7d=today["product_id"].map(ch7) * 100, change_30d=today["product_id"].map(ch30) * 100,
                   signal=today["product_id"].map(sig_map["signal"]).map(BADGE),
                   low_ever=today["product_id"].map(sig_map["low_ever"]),
                   target=today["product_id"].map(sig_map["target_gbp"]))
tbl = tbl.sort_values(["generation", "gbp_per_gb"])[
    ["name", "generation", "signal", "price_gbp", "gbp_per_gb", "low_ever", "target", "retailer",
     "change_7d", "change_30d", "url"]]
if tbl["target"].isna().all():  # no targets set yet: hide the empty column
    tbl = tbl.drop(columns="target")
st.dataframe(tbl, hide_index=True, width="stretch", column_config={
    "name": "Kit", "generation": "Type", "retailer": "Cheapest at", "signal": "Signal",
    "low_ever": st.column_config.NumberColumn("Lowest seen", format="£%.2f"),
    "target": st.column_config.NumberColumn("Your target", format="£%.2f",
                                            help="Set in data/retail/targets.csv (editable on GitHub)."),
    "price_gbp": st.column_config.NumberColumn("Price", format="£%.2f"),
    "gbp_per_gb": st.column_config.NumberColumn("£/GB", format="£%.2f"),
    "change_7d": st.column_config.NumberColumn("7-day change", format="%+.1f%%"),
    "change_30d": st.column_config.NumberColumn("30-day change", format="%+.1f%%"),
    "url": st.column_config.LinkColumn("Listing", display_text="Open"),
})
st.caption("Changes show blank until there's enough history (7 or 30 days of checks). To get a 🎯 alert when a kit "
           "drops below the price you'd pay, add it to `data/retail/targets.csv` (you can edit it on GitHub).")

# ------------------------------------------------------------------ charts
if best["date"].nunique() < 2:
    st.info("Price charts and the shop-vs-contract comparison appear after the second day of checks.", icon="📈")
    with st.expander("Last check, listing by listing"):
        st.dataframe(status[["name", "retailer", "status", "price_gbp", "method", "detail"]], hide_index=True,
                     width="stretch")
    st.stop()
a, b = st.columns(2, gap="large")
with a:
    gi = retail.generation_index(best)
    gi.columns = [str(c) for c in gi.columns]
    fig = charts.line(gi, "Typical price per GB: DDR4 vs DDR5", "£ per GB", ",.2f", height=360)
    fig.update_traces(mode="lines+markers")
    st.plotly_chart(fig, width="stretch")
with b:
    pick = st.selectbox("Price history for", sorted(h["name"].unique()), key="ret_pick")
    one = h[h["name"] == pick].pivot_table(index="ts", columns="retailer", values="price_gbp", aggfunc="last")
    fig = charts.line(one, None, "£", ",.2f", height=330)
    fig.update_traces(mode="lines+markers")
    st.plotly_chart(fig, width="stretch")

# ------------------------------------------------------------------ retail vs contract
st.subheader("Shop prices vs what PC makers pay")
dram = curated.dram_contract_prices().set_index("date")["index_mid"]
ret = gi.resample("QE").mean()
both = pd.concat([ret, dram.rename("Contract price index")], axis=1, sort=True).dropna()  # quarters with both
if len(both) >= 2:
    both.index = both.index.to_period("Q").strftime("%YQ%q")
    st.plotly_chart(charts.line(both / both.iloc[0] * 100, f"Rebased to 100 in {both.index[0]}", "Index", ",.0f"),
                    width="stretch")
    st.caption("Quarterly averages. Shop prices usually follow contract prices with a lag of a few months.")
else:
    st.caption("Once shop prices cover two or more quarters that also have contract-price data, this chart "
               "compares them with the TrendForce contract-price index. Shop prices usually follow contract prices "
               "with a lag of a few months.")

with st.expander("Last check, listing by listing"):
    st.dataframe(status[["name", "retailer", "status", "price_gbp", "method", "detail"]], hide_index=True,
                 width="stretch")
    st.caption("blocked = the shop refused automated access (or robots.txt disallows it); no_price = page loaded "
               "but no price was found. Edit `data/retail/products.csv` to swap listings, or add verified prices "
               "by hand in `data/retail/manual_prices.csv`.")
