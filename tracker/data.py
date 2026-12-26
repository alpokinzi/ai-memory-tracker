"""Live data sources: Yahoo Finance (prices, financials, capex) and FRED (price indices).

Every fetch goes through a small disk cache:
- a cached result is reused while younger than its TTL (15 min for prices,
  24 h for statements and FRED; see config);
- `invalidate()` (the dashboard's Refresh button) marks everything stale
  without deleting it;
- if a refetch fails (offline, rate limit, API change) the last cached copy is
  served, however old, so the dashboard keeps working;
- with no local cache at all (a fresh cloud deploy), the committed snapshot in
  data/snapshot/ is served instead. `python refresh.py --snapshot` rebuilds it.
"""
from __future__ import annotations

import io
import json
import logging
import time
from typing import Callable

import pandas as pd
import requests

from .config import CACHE_DIR, FX_FOR, PRICE_TTL_MINUTES, SLOW_TTL_HOURS, SNAPSHOT_DIR

log = logging.getLogger(__name__)

PRICE_TTL_S = PRICE_TTL_MINUTES * 60
SLOW_TTL_S = SLOW_TTL_HOURS * 3600
_INVALIDATED = CACHE_DIR / ".invalidated"
_SNAPSHOT_META = SNAPSHOT_DIR / "meta.json"
_from_snapshot: set[str] = set()  # keys currently served from the snapshot


def invalidate() -> None:
    """Mark every cached result stale; the next read refetches (with fallback)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _INVALIDATED.touch()


def minutes_since_invalidated() -> float:
    """Minutes since the last manual refresh (inf if never)."""
    if not _INVALIDATED.exists():
        return float("inf")
    return (time.time() - _INVALIDATED.stat().st_mtime) / 60


def _is_fresh(path, ttl_s: float) -> bool:
    if not path.exists():
        return False
    mtime = path.stat().st_mtime
    stale_marker = _INVALIDATED.stat().st_mtime if _INVALIDATED.exists() else 0
    return mtime > stale_marker and (time.time() - mtime) < ttl_s


def _cached(key: str, fetch: Callable[[], pd.DataFrame], ttl_s: float) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.pkl"
    if _is_fresh(path, ttl_s):
        return pd.read_pickle(path)
    try:
        df = fetch()
        if df is not None and not df.empty:
            df.to_pickle(path)
            _from_snapshot.discard(key)
            return df
    except Exception as exc:  # network errors, API changes, rate limits
        log.warning("fetch failed for %s: %s", key, exc)
    if path.exists():
        return pd.read_pickle(path)
    snap = SNAPSHOT_DIR / f"{key}.parquet"
    if snap.exists():
        _from_snapshot.add(key)
        return pd.read_parquet(snap)
    return pd.DataFrame()


# --------------------------------------------------------------------------- snapshot
def _snapshot_meta() -> dict:
    try:
        return json.loads(_SNAPSHOT_META.read_text())
    except (OSError, ValueError):
        return {}


def write_snapshot() -> int:
    """Copy every cached result to data/snapshot/ as parquet (portable across
    Python/pandas versions, unlike pickle). Returns the number of files written.

    meta.json keeps each file's fetch time, so files that failed to refresh
    keep their older date and the app never overstates how fresh it is."""
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    fetched = _snapshot_meta().get("fetched_utc", {})
    n = 0
    for pkl in CACHE_DIR.glob("*.pkl"):
        df = pd.read_pickle(pkl)
        if df.empty:
            continue
        df.columns = df.columns.astype(str)  # parquet needs string column names
        df.to_parquet(SNAPSHOT_DIR / f"{pkl.stem}.parquet")
        fetched[pkl.stem] = pd.Timestamp.fromtimestamp(pkl.stat().st_mtime, tz="UTC").isoformat()
        n += 1
    _SNAPSHOT_META.write_text(json.dumps({"fetched_utc": fetched}, indent=1, sort_keys=True))
    return n


def snapshot_date() -> pd.Timestamp | None:
    """Fetch time (UTC) of the oldest snapshot data currently on screen."""
    fetched = _snapshot_meta().get("fetched_utc", {})
    times = [pd.Timestamp(fetched[k]) for k in _from_snapshot if k in fetched]
    return min(times) if times else None


def serving_snapshot() -> bool:
    """True if any data on screen came from the snapshot rather than a live fetch."""
    return bool(_from_snapshot)


def fetched_at(kind: str) -> pd.Timestamp | None:
    """Most recent successful fetch time for a kind of data ('close', 'fin', 'capex', 'fred')."""
    times = [f.stat().st_mtime for f in CACHE_DIR.glob(f"{kind}_*.pkl")]
    return pd.Timestamp.fromtimestamp(max(times)) if times else None  # local time, like Timestamp.now()


def _safe_key(*parts: object) -> str:
    return "_".join(str(p) for p in parts).replace("^", "idx").replace("=", "").replace(".", "-").replace("/", "-")


# --------------------------------------------------------------------------- prices
def _yf_close(tickers: list[str], start: str) -> pd.DataFrame:
    import yfinance as yf

    # threads=False: yfinance's internal sqlite cache raises "database is locked"
    # under concurrent downloads, silently dropping tickers.
    raw = yf.download(tickers, start=start, auto_adjust=True, progress=False, threads=False)
    if raw.empty:
        return pd.DataFrame()
    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
    if isinstance(close, pd.Series):
        close = close.to_frame(tickers[0])
    if list(close.columns) == ["Close"]:
        close.columns = tickers[:1]
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close.dropna(axis=1, how="all")


def _download_close(tickers: list[str], start: str) -> pd.DataFrame:
    close = _yf_close(tickers, start)
    missing_tickers = [t for t in tickers if t not in close.columns]
    for t in missing_tickers:  # one retry each, individually
        one = _yf_close([t], start)
        if not one.empty:
            close = close.join(one, how="outer") if not close.empty else one
    missing_tickers = [t for t in tickers if t not in close.columns]
    if missing_tickers:
        # Don't cache a partial result; the caller falls back to an older cache.
        raise RuntimeError(f"no data for {missing_tickers}")
    return close.sort_index()


def get_close_prices(tickers: list[str], start: str = "2015-01-01", usd: bool = True) -> pd.DataFrame:
    """Adjusted daily closes, one column per ticker. Non-USD listings converted to USD if `usd`.

    If an FX rate can't be loaded, that listing is dropped rather than
    silently returned in the wrong currency.
    """
    fx_needed = {FX_FOR[t] for t in tickers if usd and t in FX_FOR}
    all_tickers = sorted(set(tickers) | fx_needed)
    key = _safe_key("close", start, *all_tickers)
    close = _cached(key, lambda: _download_close(all_tickers, start), PRICE_TTL_S)
    if close.empty:
        return close
    close = close.copy()
    if usd:
        for t in tickers:
            if t in FX_FOR and t in close:
                fx = FX_FOR[t]
                if fx in close:
                    close[t] = close[t] / close[fx].ffill()
                else:
                    close = close.drop(columns=t)
                    log.warning("dropping %s: %s rate unavailable", t, fx)
    cols = [t for t in tickers if t in close.columns]
    return close[cols].dropna(how="all")


# --------------------------------------------------------------------------- financials
_INCOME_ROWS = {
    "Total Revenue": "revenue",
    "Gross Profit": "gross_profit",
    "Operating Income": "operating_income",
    "Net Income": "net_income",
}


def _fetch_quarterly_income(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    t = yf.Ticker(ticker)
    stmt = t.quarterly_income_stmt
    if stmt is None or stmt.empty:
        return pd.DataFrame()
    rows = {v: stmt.loc[k] for k, v in _INCOME_ROWS.items() if k in stmt.index}
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df.index)
    df = df.sort_index().astype(float)
    try:
        currency = t.info.get("financialCurrency")
    except Exception:
        currency = None
    df["currency"] = currency or "USD"
    return df


def get_quarterly_financials(ticker: str) -> pd.DataFrame:
    """Recent quarterly income-statement lines (Yahoo typically returns ~5 quarters).

    Adds gross/operating/net margins, which are currency-neutral and so
    comparable across USD, KRW and TWD reporters.
    """
    df = _cached(_safe_key("fin", ticker), lambda: _fetch_quarterly_income(ticker), SLOW_TTL_S)
    if df.empty:
        return df
    df = df.copy()
    for col, name in [("gross_profit", "gross_margin"), ("operating_income", "operating_margin"), ("net_income", "net_margin")]:
        if col in df and "revenue" in df:
            df[name] = df[col] / df["revenue"]
    return df


def _fetch_quarterly_capex(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    cf = yf.Ticker(ticker).quarterly_cashflow
    if cf is None or cf.empty or "Capital Expenditure" not in cf.index:
        return pd.DataFrame()
    s = cf.loc["Capital Expenditure"].astype(float).abs()
    s.index = pd.to_datetime(s.index)
    return s.sort_index().to_frame("capex")


def get_quarterly_capex(ticker: str) -> pd.Series:
    df = _cached(_safe_key("capex", ticker), lambda: _fetch_quarterly_capex(ticker), SLOW_TTL_S)
    return df["capex"].dropna() if not df.empty else pd.Series(dtype=float)


# --------------------------------------------------------------------------- FRED
def _fetch_fred(series_id: str) -> pd.DataFrame:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    # FRED stalls on unfamiliar User-Agent strings; requests' default UA works.
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))
    date_col = df.columns[0]
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.set_index(date_col)
    df.columns = [series_id]
    df[series_id] = pd.to_numeric(df[series_id], errors="coerce")
    return df.dropna()


def get_fred_series(series_id: str) -> pd.Series:
    df = _cached(_safe_key("fred", series_id), lambda: _fetch_fred(series_id), SLOW_TTL_S)
    return df[series_id] if not df.empty else pd.Series(dtype=float)
