"""Home: the plain-English landing page. No jargon, just the story and the numbers that tell it."""
import streamlit as st

from tracker import curated, retail
from tracker.config import AUTHOR
from tracker.ui import live_strip, load_revenue, page_setup

page_setup("", live=False)  # styles and sidebar only; the hero below is the title

dram = curated.dram_contract_prices()
rev_total = curated.dram_industry_revenue()
share = curated.dram_market_share()
rev = load_revenue()
nv = rev.query("company == 'Nvidia'").set_index("period_end")["value_usd_bn"]
cx = share[share["company"] == "CXMT"].set_index("quarter")["share_pct"]

price_x = dram["index_mid"].iloc[-1] / 100
base_q = dram["quarter"].iloc[0]
rev_x = rev_total["revenue_usd_bn"].iloc[-1] / rev_total["revenue_usd_bn"].iloc[0]

# ------------------------------------------------------------------ hero
st.markdown(f"""
<div class="amt-hero">
  <div class="amt-hero-kicker">A data project by {AUTHOR['name']}</div>
  <h1>Why is computer memory suddenly so expensive?</h1>
  <p>I went to upgrade the RAM in my PC and the price had shot up. The reason turned out to be
  the AI boom. This site follows the money from AI data centres all the way to the memory chips
  in your computer, using live market data.</p>
</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------ big numbers
c1, c2, c3, c4 = st.columns(4)
cards = [
    (c1, f"{price_x:.1f}x", "Memory chip prices",
     f"What PC makers pay for memory chips is about {price_x:.1f} times what it was in early 2025 (TrendForce)."),
    (c2, f"{rev_x:.0f}x", "Memory industry sales",
     f"Quarterly sales of memory chips grew from ${rev_total['revenue_usd_bn'].iloc[0]:.0f}bn "
     f"to ${rev_total['revenue_usd_bn'].iloc[-1]:.0f}bn."),
    (c3, f"${nv.iloc[-1]:.0f}bn", "Nvidia's AI chip sales",
     f"In just three months, up {nv.iloc[-1] / nv.iloc[-5] - 1:.0%} on a year ago. Each AI chip needs a lot of memory."),
    (c4, f"{cx.iloc[-1]:.0f}%", "China's newcomer",
     f"CXMT's slice of the memory market, up from {cx.iloc[0]:.0f}% a year earlier. More supply could bring prices down."),
]
for col, big, label, text in cards:
    col.markdown(f"""<div class="amt-stat"><div class="amt-stat-big">{big}</div>
    <div class="amt-stat-label">{label}</div><div class="amt-stat-text">{text}</div></div>""",
                 unsafe_allow_html=True)

# ------------------------------------------------------------------ live prices
st.markdown("## Live share prices")
st.caption("The companies at the centre of the story. Updates every minute while you watch.")
live_strip()

# ------------------------------------------------------------------ the story
st.markdown("## The story in four steps")
steps = [
    ("🤖", "AI needs huge data centres",
     "Microsoft, Google, Amazon and Meta are spending over $100bn every three months on data centres."),
    ("🧠", "Every AI chip needs special memory",
     "Nvidia's AI chips use HBM, a super-fast memory made by stacking ordinary memory chips on top of each other."),
    ("🏭", "Factories can't make everything",
     "Making HBM uses about three times the factory space of normal memory, so less is left for PCs and phones."),
    ("💷", "So your RAM costs more",
     "Less normal memory to go round means higher prices for everyone, and record profits for the three big makers."),
]
cols = st.columns(4, gap="medium")
for i, (col, (icon, title, text)) in enumerate(zip(cols, steps), start=1):
    col.markdown(f"""<div class="amt-step"><div class="amt-step-num">{i}</div><div class="amt-step-icon">{icon}</div>
    <div class="amt-step-title">{title}</div><div class="amt-step-text">{text}</div></div>""",
                 unsafe_allow_html=True)

# ------------------------------------------------------------------ the question
st.markdown("## The big question")
a, b = st.columns(2, gap="large")
a.markdown("""<div class="amt-card amt-card-blue"><b>📈 A lasting shift?</b><br>
If AI keeps growing, demand for memory could stay ahead of supply for years, keeping prices high.</div>""",
           unsafe_allow_html=True)
b.markdown("""<div class="amt-card amt-card-red"><b>🔄 Or just another boom-and-bust?</b><br>
Memory has always gone through booms and crashes. New factories, including China's CXMT, could flood the market.</div>""",
           unsafe_allow_html=True)
st.caption("The dashboard pages test both sides with real data. Nothing here is investment advice.")

# ------------------------------------------------------------------ where next
st.markdown("## Explore")
n1, n2, n3 = st.columns(3, gap="medium")
_sig = retail.signals(retail.daily_best(retail.history()))
_drops = 0 if _sig.empty else int((_sig["signal"].isin(["price drop", "new low"]) | _sig["below_target"]).sum())
with n1.container(border=True):
    st.markdown("**🛒 RAM prices you'd actually pay**")
    st.caption("DDR4 and DDR5 kits tracked at UK retailers, with price-drop signals."
               + (f" **{_drops} price drop{'s' if _drops != 1 else ''} right now.**" if _drops else ""))
    st.page_link("views/retail.py", label="Open RAM Prices", icon=":material/arrow_forward:")
with n2.container(border=True):
    st.markdown("**📊 The full dashboard**")
    st.caption("Headline numbers, stock performance and the evidence so far.")
    st.page_link("views/overview.py", label="Open Dashboard", icon=":material/arrow_forward:")
with n3.container(border=True):
    st.markdown("**👋 About me and the method**")
    st.caption("Who built this, where the data comes from, and a jargon buster.")
    st.page_link("views/about.py", label="Open About", icon=":material/arrow_forward:")

with st.expander("Jargon buster"):
    st.markdown("""
- **RAM / DRAM**: the short-term memory in every computer and phone. "RAM" is what you buy; "DRAM" is the chip inside.
- **DDR4 / DDR5**: the older and newer generations of PC memory.
- **HBM**: High Bandwidth Memory, stacked DRAM chips used in AI accelerators like Nvidia's.
- **Contract price**: the price big buyers (PC and phone makers) pay chipmakers, agreed each quarter.
- **Data-centre capex**: money tech giants spend building data centres.
- **Market share**: each company's slice of total sales.
""")
