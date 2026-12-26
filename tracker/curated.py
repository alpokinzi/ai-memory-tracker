"""Loaders for hand-curated datasets in data/curated/.

These cover things with no free, reliable API (DRAM contract prices, market
share, HBM share, CXMT). Every row carries `source` and `confidence` columns;
edit the CSVs to extend or correct them - the dashboard picks changes up
automatically, and `freshness()` flags files whose next report is probably out.
"""
from __future__ import annotations

import pandas as pd

from .analytics import index_from_changes
from .config import CURATED_DIR, CURATED_RELEASE_LAG_DAYS


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(CURATED_DIR / name)


def period_end(p: pd.Series) -> pd.Series:
    """'2026Q2' -> 2026-06-30, '2023' -> 2023-12-31."""
    p = p.astype(str)
    return pd.Series(
        [pd.Period(x, freq="Q" if "Q" in x else "Y").to_timestamp(how="end").normalize() for x in p],
        index=p.index,
    )


def _with_others(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Add an 'Others' row per quarter = 100% minus the listed suppliers."""
    others = (
        df.groupby(["quarter", "date"], as_index=False)["share_pct"].sum()
        .assign(company="Others", share_pct=lambda d: (100 - d["share_pct"]).clip(lower=0),
                source=source, confidence="derived")
    )
    return pd.concat([df, others], ignore_index=True).sort_values(["date", "company"])


def dram_market_share() -> pd.DataFrame:
    """Counterpoint series (includes CXMT and Nanya), the primary share dataset."""
    df = _read("dram_market_share.csv")
    df["date"] = period_end(df["quarter"])
    return _with_others(df, "Residual (100% minus listed)")


def dram_market_share_trendforce() -> pd.DataFrame:
    """TrendForce big-three shares and revenues, used as a cross-check."""
    df = _read("dram_market_share_trendforce.csv")
    df["date"] = period_end(df["quarter"])
    return df


def dram_industry_revenue() -> pd.DataFrame:
    df = _read("dram_industry_revenue.csv")
    df["date"] = period_end(df["quarter"])
    return df


def dram_contract_prices() -> pd.DataFrame:
    """Quarterly contract-price change ranges plus a chained index (quarter before
    the first row = 100) built from range midpoints, with low/high envelopes."""
    df = _read("dram_contract_price_qoq.csv")
    df["date"] = period_end(df["quarter"])
    df["mid_pct"] = (df["low_pct"] + df["high_pct"]) / 2
    df["index_mid"] = index_from_changes(df["mid_pct"]).values
    df["index_low"] = index_from_changes(df["low_pct"]).values
    df["index_high"] = index_from_changes(df["high_pct"]).values
    return df


def hbm_market_share() -> pd.DataFrame:
    df = _read("hbm_market_share.csv")
    df["date"] = period_end(df["period"])
    return df


def quarterly_revenue() -> pd.DataFrame:
    df = _read("quarterly_revenue.csv")
    df["period_end"] = pd.to_datetime(df["period_end"])
    return df.sort_values("period_end")


def extend_with_live(curated: pd.DataFrame, live: pd.DataFrame, company: str, metric: str) -> pd.DataFrame:
    """Append live quarterly revenue (from `data.get_quarterly_financials`) for
    quarters newer than the curated series, so the history extends itself.

    Only USD reporters, and only quarters >45 days past the last curated one
    (Yahoo's period-end dates differ from fiscal dates by a few days).
    """
    if live.empty or "revenue" not in live or live["currency"].iloc[-1] != "USD":
        return curated
    mask = (curated["company"] == company) & (curated["metric"] == metric)
    last = curated.loc[mask, "period_end"].max()
    rev = live["revenue"].dropna()
    new = rev[rev.index > last + pd.Timedelta(days=45)] if pd.notna(last) else rev
    if new.empty:
        return curated
    rows = pd.DataFrame({
        "period_end": new.index, "company": company, "metric": metric,
        "value_usd_bn": (new.values / 1e9).round(2),
        "source": "Yahoo Finance (live, auto-appended)", "confidence": "medium",
    })
    return pd.concat([curated, rows], ignore_index=True).sort_values("period_end")


def cxmt_share_capacity() -> pd.DataFrame:
    df = _read("cxmt_share_capacity.csv")
    df["date"] = period_end(df["period"])
    return df


def cxmt_tech_gap() -> pd.DataFrame:
    df = _read("cxmt_tech_gap.csv")
    df["gap_years"] = df["cxmt_year"] - df["leader_year"]
    return df


def _timeline(name: str) -> pd.DataFrame:
    df = _read(name)
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date")


def cxmt_timeline() -> pd.DataFrame:
    return _timeline("cxmt_timeline.csv")


def industry_timeline() -> pd.DataFrame:
    return _timeline("industry_timeline.csv")


# --------------------------------------------------------------------------- freshness
def freshness(today: pd.Timestamp | None = None) -> pd.DataFrame:
    """One row per curated file: latest period covered, when the next update is
    expected, and whether it's overdue. Also flags past-quarter forecasts that
    were never replaced with reported figures."""
    today = (today or pd.Timestamp.today()).normalize()
    latest = {
        "dram_market_share.csv": period_end(_read("dram_market_share.csv")["quarter"]).max(),
        "dram_contract_price_qoq.csv": period_end(_read("dram_contract_price_qoq.csv")["quarter"]).max(),
        "hbm_market_share.csv": period_end(_read("hbm_market_share.csv")["period"]).max(),
        # The laggiest company decides when the file needs attention.
        "quarterly_revenue.csv": quarterly_revenue().groupby("company")["period_end"].max().min(),
        "cxmt_timeline.csv": cxmt_timeline()["date"].max(),
    }
    rows = []
    for name, last in latest.items():
        due = last + pd.Timedelta(days=CURATED_RELEASE_LAG_DAYS[name])
        rows.append({"file": name, "latest": last.date(), "next_expected": due.date(),
                     "status": "update due" if today > due else "current", "note": ""})

    prices = _read("dram_contract_price_qoq.csv")
    ended = period_end(prices["quarter"]) + pd.Timedelta(days=75) < today
    stale_fc = prices.loc[(prices["status"] == "forecast") & ended, "quarter"].tolist()
    if stale_fc:
        row = next(r for r in rows if r["file"] == "dram_contract_price_qoq.csv")
        row["status"] = "update due"
        row["note"] = f"forecast still used for {', '.join(stale_fc)}; replace with reported figure"
    return pd.DataFrame(rows)
