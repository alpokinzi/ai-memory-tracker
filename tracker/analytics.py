"""Pure analysis functions: returns, risk, correlation and cycle detection.

No Streamlit or network code here, so everything is easy to unit test.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import TRADING_DAYS


# --------------------------------------------------------------------------- basics
def rebase(df: pd.DataFrame | pd.Series, base: float = 100.0):
    """Index each series to `base` at its first valid value."""
    def _one(s: pd.Series) -> pd.Series:
        s = s.dropna()
        return s / s.iloc[0] * base if len(s) else s
    return _one(df) if isinstance(df, pd.Series) else df.apply(_one)


def index_from_changes(pct_changes: pd.Series, base: float = 100.0) -> pd.Series:
    """Chain % changes (e.g. QoQ +10, -5) into an index starting at `base` before the first change."""
    return base * (1 + pd.Series(pct_changes, dtype=float) / 100).cumprod()


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change(fill_method=None)


def to_weekly_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Friday-to-Friday returns. Avoids the Seoul/New York time-zone bias of daily data."""
    return prices.resample("W-FRI").last().pct_change(fill_method=None).dropna(how="all")


def period_return(s: pd.Series, months: int) -> float:
    s = s.dropna()
    if s.empty:
        return np.nan
    start = s.index[-1] - pd.DateOffset(months=months)
    past = s[s.index <= start]
    return s.iloc[-1] / past.iloc[-1] - 1 if len(past) else np.nan


def cagr(s: pd.Series) -> float:
    s = s.dropna()
    years = (s.index[-1] - s.index[0]).days / 365.25 if len(s) > 1 else 0
    return (s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan


def annual_vol(s: pd.Series) -> float:
    return s.dropna().pct_change().std() * np.sqrt(TRADING_DAYS)


def sharpe(s: pd.Series, rf: float = 0.0) -> float:
    """Annualised Sharpe ratio from daily prices (rf as an annual rate)."""
    r = s.dropna().pct_change().dropna()
    if r.std() == 0 or r.empty:
        return np.nan
    excess = r - rf / TRADING_DAYS
    return excess.mean() / r.std() * np.sqrt(TRADING_DAYS)


def drawdown(s: pd.Series) -> pd.Series:
    s = s.dropna()
    return s / s.cummax() - 1


def max_drawdown(s: pd.Series) -> float:
    dd = drawdown(s)
    return dd.min() if len(dd) else np.nan


def beta(asset: pd.Series, market: pd.Series) -> float:
    """Beta on weekly returns (robust to cross-market time-zone gaps)."""
    w = to_weekly_returns(pd.concat([asset, market], axis=1)).dropna()
    if len(w) < 10 or w.iloc[:, 1].var() == 0:
        return np.nan
    return w.cov().iloc[0, 1] / w.iloc[:, 1].var()


def rolling_vol(prices: pd.DataFrame, window: int = 63) -> pd.DataFrame:
    return daily_returns(prices).rolling(window).std() * np.sqrt(TRADING_DAYS)


def scorecard(prices: pd.DataFrame, market: pd.Series) -> pd.DataFrame:
    """One row per column: trailing returns, CAGR, vol, Sharpe, max drawdown, beta."""
    rows = {}
    for c in prices.columns:
        s = prices[c].dropna()
        if len(s) < 30:
            continue
        rows[c] = {
            "1M": period_return(s, 1), "6M": period_return(s, 6), "1Y": period_return(s, 12),
            "3Y": period_return(s, 36), "CAGR": cagr(s), "Volatility": annual_vol(s),
            "Sharpe": sharpe(s), "Max drawdown": max_drawdown(s), "Beta vs S&P": beta(s, market),
        }
    return pd.DataFrame(rows).T


# --------------------------------------------------------------------------- correlation
def rolling_corr(a: pd.Series, b: pd.Series, window: int = 26) -> pd.Series:
    """Rolling correlation of weekly returns (window in weeks)."""
    w = to_weekly_returns(pd.concat([a, b], axis=1)).dropna()
    return w.iloc[:, 0].rolling(window).corr(w.iloc[:, 1])


def lead_lag(a: pd.Series, b: pd.Series, max_lag: int = 8) -> pd.Series:
    """Correlation of weekly returns of `a` with `b` shifted by k weeks.
    Positive k: `a` today vs `b` k weeks later, i.e. a peak at k>0 means `a` leads."""
    w = to_weekly_returns(pd.concat([a, b], axis=1)).dropna()
    x, y = w.iloc[:, 0], w.iloc[:, 1]
    return pd.Series({k: x.corr(y.shift(-k)) for k in range(-max_lag, max_lag + 1)}, name="corr")


def hhi(shares_pct: pd.Series) -> float:
    """Herfindahl-Hirschman index from % shares (0-10,000). >2,500 = highly concentrated."""
    return float((shares_pct.astype(float) ** 2).sum())


# --------------------------------------------------------------------------- cycles
def zigzag_pivots(s: pd.Series, threshold: float = 0.4) -> pd.DataFrame:
    """Alternating peaks and troughs where price moved at least `threshold` (e.g. 0.4 = 40%)
    from the last pivot. The final pivot is provisional (the swing may not be over)."""
    s = s.dropna()
    if len(s) < 3:
        return pd.DataFrame(columns=["date", "price", "kind"])
    pivots = []
    hi_i, hi_p = s.index[0], s.iloc[0]
    lo_i, lo_p = s.index[0], s.iloc[0]
    trend = 0  # +1 rising leg, -1 falling leg, 0 not yet decided
    for t, p in s.iloc[1:].items():
        if p > hi_p:
            hi_i, hi_p = t, p
        if p < lo_p:
            lo_i, lo_p = t, p
        if trend >= 0 and 1 - p / hi_p >= threshold and (trend == 1 or hi_i > lo_i):
            if trend == 0:
                pivots.append((lo_i, lo_p, "trough"))
            pivots.append((hi_i, hi_p, "peak"))  # rally ended: confirm the peak
            trend, lo_i, lo_p = -1, t, p
        elif trend <= 0 and p / lo_p - 1 >= threshold and (trend == -1 or lo_i > hi_i):
            if trend == 0:
                pivots.append((hi_i, hi_p, "peak"))
            pivots.append((lo_i, lo_p, "trough"))  # sell-off ended: confirm the trough
            trend, hi_i, hi_p = 1, t, p
        elif trend == 0 and hi_p / lo_p - 1 >= threshold:
            # first leg: whichever extreme came first is the starting pivot
            first = (lo_i, lo_p, "trough") if lo_i < hi_i else (hi_i, hi_p, "peak")
            pivots.append(first)
            trend = 1 if first[2] == "trough" else -1
            if trend == 1:
                lo_i, lo_p = hi_i, hi_p
            else:
                hi_i, hi_p = lo_i, lo_p
    ext_i, ext_p = (hi_i, hi_p) if trend == 1 else (lo_i, lo_p)
    if trend != 0:
        pivots.append((ext_i, ext_p, ("peak" if trend == 1 else "trough") + " (provisional)"))
    return pd.DataFrame(pivots, columns=["date", "price", "kind"])


def cycle_table(piv: pd.DataFrame) -> pd.DataFrame:
    """Each upswing (trough -> peak): start, end, length in months and % gain."""
    rows = []
    for i in range(len(piv) - 1):
        a, b = piv.iloc[i], piv.iloc[i + 1]
        if a["kind"].startswith("trough") and b["kind"].startswith("peak"):
            rows.append({"start": a["date"], "end": b["date"],
                         "months": round((b["date"] - a["date"]).days / 30.44, 1),
                         "gain": b["price"] / a["price"] - 1,
                         "ongoing": "provisional" in b["kind"]})
    return pd.DataFrame(rows)


def upcycle_overlay(s: pd.Series, piv: pd.DataFrame) -> pd.DataFrame:
    """Each upswing rebased to 100 at its trough, indexed by weeks since trough."""
    out = {}
    for _, c in cycle_table(piv).iterrows():
        seg = s[(s.index >= c["start"]) & (s.index <= c["end"])]
        seg = seg / seg.iloc[0] * 100
        label = f"{c['start']:%Y}–{c['end']:%Y}" + (" (now)" if c["ongoing"] else "")
        out[label] = pd.Series(seg.values, index=range(len(seg)))
    return pd.DataFrame(out)
