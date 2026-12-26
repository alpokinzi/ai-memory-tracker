"""Streamlit glue: cached loaders, the shared sidebar, and small display helpers."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import curated, data, live
from .config import BENCHMARKS, COMPANIES, PRICE_TTL_MINUTES, SLOW_TTL_HOURS

# Streamlit's in-memory cache sits in front of the disk cache in `data`; keep
# the two TTLs aligned so a page rerun never serves older data than disk has.
_PRICE_TTL = PRICE_TTL_MINUTES * 60
_SLOW_TTL = SLOW_TTL_HOURS * 3600


_CSS = """
<style>
  .block-container, [data-testid="stMainBlockContainer"] {padding-top: 4.2rem; max-width: 1400px;}
  [data-testid="stMetricValue"] {font-size: 1.45rem;}
  [data-testid="stMetricLabel"] p {font-size: .82rem; opacity: .85;}
  h1 {font-size: 2rem !important; letter-spacing: -.02em;}
  h2, h3 {letter-spacing: -.01em;}
  .amt-kicker {font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; opacity: .65; margin-bottom: -.4rem;}
  /* landing page */
  .amt-hero {background: linear-gradient(135deg, #0f2a4a 0%, #1f5fa8 55%, #2a78d6 100%); color: #fff;
             border-radius: 18px; padding: 2.4rem 2.6rem; margin: .4rem 0 1.4rem 0;}
  .amt-hero h1 {color: #fff !important; font-size: 2.5rem !important; line-height: 1.15; margin: .3rem 0 .8rem 0; padding: 0;}
  .amt-hero p {font-size: 1.12rem; max-width: 46rem; opacity: .92; margin: 0;}
  .amt-hero-kicker {font-size: .8rem; text-transform: uppercase; letter-spacing: .12em; opacity: .8;}
  .amt-stat {border: 1px solid rgba(128,128,128,.25); border-radius: 14px; padding: 1.1rem 1.2rem; min-height: 205px;}
  .amt-stat-big {font-size: 2.3rem; font-weight: 700; color: #2a78d6; line-height: 1.1;}
  .amt-stat-label {font-weight: 600; margin: .25rem 0 .35rem 0;}
  .amt-stat-text {font-size: .88rem; opacity: .75;}
  .amt-step {background: rgba(42,120,214,.06); border-radius: 14px; padding: 1.2rem; min-height: 265px; position: relative;}
  .amt-step-num {position: absolute; top: .9rem; right: 1rem; font-weight: 700; opacity: .25; font-size: 1.6rem;}
  .amt-step-icon {font-size: 1.9rem;}
  .amt-step-title {font-weight: 650; margin: .4rem 0 .3rem 0;}
  .amt-step-text {font-size: .9rem; opacity: .8;}
  .amt-card {border-radius: 14px; padding: 1.1rem 1.3rem; line-height: 1.55;}
  .amt-card-blue {background: rgba(42,120,214,.09); border-left: 4px solid #2a78d6;}
  .amt-card-red {background: rgba(227,73,72,.08); border-left: 4px solid #e34948;}
  .amt-profile {display: flex; gap: 1.2rem; align-items: center; border: 1px solid rgba(128,128,128,.25);
                border-radius: 16px; padding: 1.3rem 1.5rem;}
  .amt-avatar {width: 72px; height: 72px; border-radius: 50%; background: linear-gradient(135deg, #1f5fa8, #2a78d6);
               color: #fff; display: flex; align-items: center; justify-content: center; font-size: 1.9rem; font-weight: 700; flex-shrink: 0;}
  .amt-plain {background: rgba(27,175,122,.08); border-left: 4px solid #1baf7a; border-radius: 10px;
              padding: .8rem 1.1rem; margin: .3rem 0 1rem 0; font-size: .95rem;}
</style>
"""


def page_setup(title: str, subtitle: str | None = None, kicker: str | None = None, live: bool = True) -> None:
    """Common header for every page: styles, title, live price strip, sidebar status."""
    st.markdown(_CSS, unsafe_allow_html=True)
    if kicker:
        st.markdown(f'<div class="amt-kicker">{kicker}</div>', unsafe_allow_html=True)
    if title:
        st.title(title)
    if subtitle:
        st.caption(subtitle)
    if live:
        live_strip()
    _sidebar_status()


# --------------------------------------------------------------------------- live strip
@st.cache_data(ttl=55, show_spinner=False)
def _quotes():
    return live.get_quotes()


@st.fragment(run_every="60s")
def live_strip() -> None:
    """Latest price + day change for each company; reruns itself every minute
    without reloading the rest of the page."""
    q, is_live = _quotes()
    if q.empty:
        st.caption("Live quotes unavailable right now.")
        return
    cols = st.columns(len(live.STRIP))
    for col, (name, t) in zip(cols, live.STRIP.items()):
        if t not in q.index:
            col.metric(name, "–", border=True)
            continue
        r = q.loc[t]
        badge = "🟢" if live.is_open(live.market_for(t), r["as_of"]) else "⚪"
        col.metric(f"{badge} {name}", live.fmt_price(t, r["price"]), f"{r['change_pct']:+.2%}", border=True,
                   help=f"Previous close {live.fmt_price(t, r['prev_close'])}. "
                        + ("Korean/Chinese quotes may be delayed ~15-20 min." if not t.isalpha() else ""))
    stamp = pd.Timestamp.now(tz="Europe/London").strftime("%H:%M:%S")
    status = f"Live · updated {stamp} UK time · refreshes every 60 s" if is_live else "Live feed paused (Yahoo unreachable): showing last quotes"
    st.caption(f"{status} · 🟢 market open ⚪ closed")


# --------------------------------------------------------------------------- loaders
@st.cache_data(ttl=_PRICE_TTL, show_spinner="Loading market data…")
def load_prices(tickers: tuple[str, ...], start: str = "2015-01-01") -> pd.DataFrame:
    return data.get_close_prices(list(tickers), start=start)


@st.cache_data(ttl=_PRICE_TTL, show_spinner="Loading market data…")
def load_company_prices(start: str = "2015-01-01") -> pd.DataFrame:
    """Company + benchmark closes in USD, columns named 'Micron', 'S&P 500', ..."""
    names = COMPANIES | BENCHMARKS
    px = data.get_close_prices(list(names.values()), start=start)
    return px.rename(columns={v: k for k, v in names.items()})


@st.cache_data(ttl=_SLOW_TTL, show_spinner="Loading financials…")
def load_financials(ticker: str) -> pd.DataFrame:
    return data.get_quarterly_financials(ticker)


@st.cache_data(ttl=_SLOW_TTL, show_spinner=False)
def load_capex(ticker: str) -> pd.Series:
    return data.get_quarterly_capex(ticker)


@st.cache_data(ttl=_SLOW_TTL, show_spinner=False)
def load_fred(series_id: str) -> pd.Series:
    return data.get_fred_series(series_id)


def load_revenue() -> pd.DataFrame:
    """Curated revenue history, auto-extended with Micron quarters newer than
    the CSV. (Nvidia's Data Center segment isn't in Yahoo's data, so that
    series still needs a CSV row after each earnings release.)"""
    return curated.extend_with_live(curated.quarterly_revenue(), load_financials(COMPANIES["Micron"]),
                                    "Micron", "Total revenue")


# --------------------------------------------------------------------------- sidebar
def _ago(ts: pd.Timestamp | None) -> str:
    if ts is None:
        return "never"
    mins = int((pd.Timestamp.now() - ts).total_seconds() // 60)
    if mins < 1:
        return "just now"
    if mins < 60:
        return f"{mins} min ago"
    return f"{mins // 60} h ago" if mins < 48 * 60 else f"{mins // 1440} days ago"


def _sidebar_status() -> None:
    with st.sidebar:
        st.markdown("#### Data status")
        st.caption(
            f"Prices: fetched {_ago(data.fetched_at('close'))} · refresh every {PRICE_TTL_MINUTES} min  \n"
            f"Financials & capex: {_ago(data.fetched_at('fin'))} · daily  \n"
            f"FRED: {_ago(data.fetched_at('fred'))} · daily"
        )
        if data.serving_snapshot():
            snap = data.snapshot_date()
            when = f"{snap:%d %b %Y}" if snap is not None else "an earlier date"
            st.warning(f"Live data source unavailable, showing a saved snapshot from {when}.", icon="📦")
        # Cooldown: on the public app, stop repeated clicks hammering Yahoo into rate-limiting us.
        cooling = data.minutes_since_invalidated() < 5
        if st.button("Refresh now", icon="🔄", width="stretch", disabled=cooling,
                     help="Just refreshed - available again in a few minutes." if cooling else None):
            data.invalidate()
            st.cache_data.clear()
            st.rerun()

        fr = curated.freshness()
        due = fr[fr["status"] == "update due"]
        if due.empty:
            st.caption("Curated datasets: all current ✓")
        else:
            with st.expander(f"⚠️ {len(due)} curated file(s) due for an update"):
                for _, r in due.iterrows():
                    note = f" {r['note']}." if r["note"] else ""
                    st.markdown(f"**{r['file']}**: covers to {r['latest']}, next report expected "
                                f"by {r['next_expected']}.{note}")
                st.caption("Edit the CSV in `data/curated/`; the dashboard picks it up on the next rerun.")


# --------------------------------------------------------------------------- widgets
def plain_english(text: str) -> None:
    """Short green 'in plain English' box at the top of a page, for non-finance readers."""
    st.markdown(f'<div class="amt-plain"><b>In plain English:</b> {text}</div>', unsafe_allow_html=True)


def date_range_picker(key: str, default: str = "3Y") -> pd.Timestamp:
    options = {"6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120}
    choice = st.segmented_control("Range", list(options), default=default, key=key) or default
    return pd.Timestamp.today().normalize() - pd.DateOffset(months=options[choice])


def data_note(df: pd.DataFrame, label: str = "Sources") -> None:
    """Show source and confidence for a curated dataset under its chart."""
    if df.empty or "source" not in df:
        return
    conf = df["confidence"].value_counts().to_dict() if "confidence" in df else {}
    conf_txt = ", ".join(f"{v} {k}" for k, v in conf.items())
    with st.expander(f"{label} · confidence: {conf_txt}"):
        st.dataframe(df, hide_index=True, width="stretch")


def missing(what: str) -> None:
    st.info(f"{what} is unavailable right now (network or upstream API). "
            "Cached data will be used automatically once it has loaded once.", icon="ℹ️")


def fmt_pct(x: float, digits: int = 1) -> str:
    return "–" if pd.isna(x) else f"{x * 100:+.{digits}f}%"
