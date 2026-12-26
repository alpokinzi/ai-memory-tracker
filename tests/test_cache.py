"""Disk cache: fresh reuse, invalidation, stale fallback, snapshot fallback; live revenue merge; freshness."""
import os
import time

import pandas as pd
import pytest

from tracker import curated, data


@pytest.fixture
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(data, "_INVALIDATED", tmp_path / "cache" / ".invalidated")
    monkeypatch.setattr(data, "SNAPSHOT_DIR", tmp_path / "snap")
    monkeypatch.setattr(data, "_SNAPSHOT_META", tmp_path / "snap" / "meta.json")
    data._from_snapshot.clear()
    return tmp_path


def boom():
    raise ConnectionError("offline")


def test_cache_reuses_fresh_result(tmp_cache):
    calls = []
    fetch = lambda: calls.append(1) or pd.DataFrame({"x": [len(calls)]})
    data._cached("k", fetch, ttl_s=60)
    data._cached("k", fetch, ttl_s=60)
    assert len(calls) == 1


def test_invalidate_forces_refetch(tmp_cache):
    calls = []
    fetch = lambda: calls.append(1) or pd.DataFrame({"x": [len(calls)]})
    data._cached("k", fetch, ttl_s=3600)
    time.sleep(0.02)
    data.invalidate()
    assert data._cached("k", fetch, ttl_s=3600)["x"].iloc[0] == 2


def test_failed_refetch_serves_stale_copy(tmp_cache):
    data._cached("k", lambda: pd.DataFrame({"x": [1]}), ttl_s=3600)
    old = time.time() - 7200
    os.utime(tmp_cache / "cache" / "k.pkl", (old, old))
    assert data._cached("k", boom, ttl_s=3600)["x"].iloc[0] == 1


def test_snapshot_used_when_no_cache(tmp_cache):
    data._cached("k", lambda: pd.DataFrame({"x": [7]}), ttl_s=3600)
    assert data.write_snapshot() == 1
    (tmp_cache / "cache" / "k.pkl").unlink()
    assert data._cached("k", boom, ttl_s=3600)["x"].iloc[0] == 7
    assert data.serving_snapshot() and data.snapshot_date() is not None


def _curated():
    return pd.DataFrame({
        "period_end": pd.to_datetime(["2026-02-26", "2026-05-28"]), "company": "Micron",
        "metric": "Total revenue", "value_usd_bn": [23.86, 41.46], "source": "x", "confidence": "high",
    })


def test_extend_with_live_appends_only_newer_quarters():
    live = pd.DataFrame({"revenue": [41.456e9, 55.0e9], "currency": "USD"},
                        index=pd.to_datetime(["2026-05-31", "2026-08-31"]))
    out = curated.extend_with_live(_curated(), live, "Micron", "Total revenue")
    assert len(out) == 3 and out.iloc[-1]["value_usd_bn"] == 55.0


def test_extend_with_live_ignores_non_usd():
    live = pd.DataFrame({"revenue": [9e12], "currency": "KRW"}, index=pd.to_datetime(["2026-08-31"]))
    assert len(curated.extend_with_live(_curated(), live, "Micron", "Total revenue")) == 2


def test_freshness_flags_overdue_files():
    assert (curated.freshness(today=pd.Timestamp("2030-01-01"))["status"] == "update due").all()
