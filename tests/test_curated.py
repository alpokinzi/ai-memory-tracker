"""Curated data integrity: every file loads, every row has provenance, numbers are sane."""
import pandas as pd
import pytest

from tracker import curated
from tracker.config import CURATED_DIR

FILES = sorted(CURATED_DIR.glob("*.csv"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_row_has_source_and_confidence(path):
    df = pd.read_csv(path)
    assert {"source", "confidence"} <= set(df.columns)
    assert df["source"].notna().all() and (df["source"].str.len() > 3).all()
    assert df["confidence"].isin(["high", "medium", "low"]).all()


def test_shares_sum_to_at_most_100():
    for df, key in [(curated.dram_market_share(), "quarter"), (curated.hbm_market_share(), "period")]:
        listed = df[df["company"] != "Others"].groupby(key)["share_pct"].sum()
        assert (listed <= 101).all() and (listed >= 90).all()


def test_contract_price_ranges_are_ordered():
    df = curated.dram_contract_prices()
    assert (df["low_pct"] <= df["high_pct"]).all()
    assert df["status"].isin(["reported", "forecast"]).all()
    assert (df["index_low"] <= df["index_high"]).all()


def test_revenue_dates_unique_per_company():
    rev = curated.quarterly_revenue()
    assert not rev.duplicated(["company", "period_end"]).any()
    assert (rev["value_usd_bn"] > 0).all()
