"""Live quote strip: quote maths, market-hours badge, failure fallback."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from tracker import live


def _daily(vals):
    return pd.DataFrame({"MU": vals}, index=pd.date_range("2026-12-21", periods=len(vals)))


def test_quote_is_last_vs_previous_close():
    q = live.quotes_from_daily(_daily([100.0, 110.0]))
    assert q.loc["MU", "price"] == 110 and abs(q.loc["MU", "change_pct"] - 0.10) < 1e-12


def test_market_hours():
    ny = ZoneInfo("America/New_York")
    assert live.is_open("US", now=datetime(2026, 12, 23, 10, 0, tzinfo=ny))
    assert not live.is_open("US", now=datetime(2026, 12, 23, 17, 0, tzinfo=ny))
    assert not live.is_open("US", now=datetime(2026, 12, 26, 11, 0, tzinfo=ny))  # Saturday


def test_holiday_counts_as_closed():
    # Christmas Day: inside hours on a weekday, but the latest bar is from the 24th
    now = datetime(2026, 12, 25, 11, 0, tzinfo=ZoneInfo("America/New_York"))
    assert not live.is_open("US", as_of=pd.Timestamp("2026-12-24"), now=now)


def test_failed_refresh_keeps_last_quotes():
    live.get_quotes(lambda t: _daily([100.0, 105.0]))

    def boom(t):
        raise ConnectionError

    q, is_live = live.get_quotes(boom)
    assert not is_live and q.loc["MU", "price"] == 105
