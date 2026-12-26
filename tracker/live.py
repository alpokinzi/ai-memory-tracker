"""Live quotes for the ticker strip at the top of every page.

Uses Yahoo's daily bars over the last few days: today's bar updates intraday,
so its close is the latest price and the bar before it is the previous close.
One batched request for all tickers, refreshed every minute by the page.
"""
from __future__ import annotations

import logging
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd

from .config import COMPANIES, CXMT_TICKER

log = logging.getLogger(__name__)

# Name -> ticker for the strip (memory makers first, then AI compute, then CXMT).
STRIP = COMPANIES | {"CXMT": CXMT_TICKER}

CURRENCY = {".KS": "₩", ".SS": "¥"}  # suffix -> symbol; US listings are $

# Regular trading sessions (local time). Holidays are caught by checking that
# Yahoo actually has a bar for today.
_SESSIONS = {
    "US": ("America/New_York", [(time(9, 30), time(16, 0))]),
    "KR": ("Asia/Seoul", [(time(9, 0), time(15, 30))]),
    "CN": ("Asia/Shanghai", [(time(9, 30), time(11, 30)), (time(13, 0), time(15, 0))]),
}

_last_good: pd.DataFrame = pd.DataFrame()  # served if a refresh fails


def market_for(ticker: str) -> str:
    if ticker.endswith(".KS"):
        return "KR"
    if ticker.endswith(".SS"):
        return "CN"
    return "US"


def is_open(market: str, as_of: pd.Timestamp | None = None, now: datetime | None = None) -> bool:
    """Inside regular hours, and (if given) the latest bar is dated today, i.e. not a holiday."""
    tz, sessions = _SESSIONS[market]
    local = (now or datetime.now(ZoneInfo("UTC"))).astimezone(ZoneInfo(tz))
    if local.weekday() >= 5:
        return False
    if as_of is not None and pd.Timestamp(as_of).date() != local.date():
        return False
    return any(start <= local.time() < end for start, end in sessions)


def quotes_from_daily(close: pd.DataFrame) -> pd.DataFrame:
    """Latest price and change vs the previous close, from a few days of daily closes."""
    rows = []
    for t in close.columns:
        s = close[t].dropna()
        if len(s) < 2:
            continue
        rows.append({"ticker": t, "price": s.iloc[-1], "prev_close": s.iloc[-2],
                     "change_pct": s.iloc[-1] / s.iloc[-2] - 1, "as_of": s.index[-1]})
    return pd.DataFrame(rows).set_index("ticker") if rows else pd.DataFrame()


def _fetch_daily(tickers: list[str]) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download(tickers, period="5d", interval="1d", auto_adjust=False,
                      progress=False, threads=False)
    if raw.empty:
        return pd.DataFrame()
    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]].set_axis(tickers[:1], axis=1)
    return close


def get_quotes(fetch=_fetch_daily) -> tuple[pd.DataFrame, bool]:
    """(quotes, is_live). Falls back to the last good quotes if Yahoo fails."""
    global _last_good
    try:
        q = quotes_from_daily(fetch(list(STRIP.values())))
        if not q.empty:
            _last_good = q
            return q, True
    except Exception as exc:  # network / rate limit
        log.warning("live quotes failed: %s", exc)
    return _last_good, False


def fmt_price(ticker: str, price: float) -> str:
    sym = next((v for k, v in CURRENCY.items() if ticker.endswith(k)), "$")
    return f"{sym}{price:,.0f}" if sym == "₩" else f"{sym}{price:,.2f}"
