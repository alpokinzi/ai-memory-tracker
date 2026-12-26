"""Analytics: returns, risk, concentration and cycle detection."""
import numpy as np
import pandas as pd
import pytest

from tracker import analytics as an


def _prices(vals, start="2024-01-01"):
    return pd.Series(vals, index=pd.bdate_range(start, periods=len(vals)), dtype=float)


def test_rebase_starts_at_100():
    df = pd.DataFrame({"a": [50, 100], "b": [np.nan, 4]}, index=pd.bdate_range("2024-01-01", periods=2))
    out = an.rebase(df)
    assert out["a"].iloc[0] == 100 and out["a"].iloc[1] == 200 and out["b"].dropna().iloc[0] == 100


def test_index_from_changes_compounds():
    assert list(an.index_from_changes(pd.Series([10, -50])).round(6)) == [110.0, 55.0]


def test_max_drawdown():
    assert an.max_drawdown(_prices([100, 120, 60, 90])) == pytest.approx(-0.5)


def test_beta_of_market_is_one():
    rng = np.random.default_rng(0)
    m = _prices(100 * np.cumprod(1 + rng.normal(0, 0.01, 400)))
    assert an.beta(m, m) == pytest.approx(1.0)


def test_hhi():
    assert an.hhi(pd.Series([50, 50])) == 5000
    assert an.hhi(pd.Series([100])) == 10000


def test_zigzag_finds_alternating_turns():
    s = pd.Series([100, 150, 200, 120, 90, 100, 160, 200, 180],
                  index=pd.date_range("2020-01-03", periods=9, freq="W-FRI"))
    piv = an.zigzag_pivots(s, 0.4)
    kinds = [k.split()[0] for k in piv["kind"]]
    assert kinds == ["trough", "peak", "trough", "peak"]
    assert piv["kind"].iloc[-1].endswith("(provisional)")
    cyc = an.cycle_table(piv)
    assert cyc["gain"].iloc[0] == pytest.approx(1.0) and cyc["ongoing"].iloc[-1]


def test_lead_lag_detects_a_leader():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2020-01-03", periods=300, freq="W-FRI")
    r = rng.normal(0, 0.03, 302)
    lead = pd.Series(100 * np.cumprod(1 + r[2:]), index=idx)
    follow = pd.Series(100 * np.cumprod(1 + r[:-2]), index=idx)  # same moves, 2 weeks later
    ll = an.lead_lag(lead, follow, 4)
    assert ll.idxmax() == 2
