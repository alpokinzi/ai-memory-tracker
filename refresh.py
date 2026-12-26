"""Prefetch every live data source into the disk cache and report curated-data freshness.

Run manually or on a schedule (e.g. Windows Task Scheduler, every 15 min in
market hours) so the dashboard always opens on fresh data:

    python refresh.py              # refresh the local cache
    python refresh.py --snapshot   # ...and rebuild data/snapshot/ (commit it for the cloud app)
"""
import logging
import sys

from tracker import curated, data
from tracker.config import BENCHMARKS, COMPANIES, CXMT_TICKER, FRED_SERIES, HYPERSCALERS


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    data.invalidate()  # force a refetch; failed sources keep their last good copy

    # Same ticker sets and start dates the pages request, so these warm their cache keys.
    jobs = {
        "company + benchmark prices": lambda: data.get_close_prices(
            list(COMPANIES.values()) + list(BENCHMARKS.values()), "2015-01-01"),
        "company + hyperscaler prices": lambda: data.get_close_prices(
            list(COMPANIES.values()) + list(HYPERSCALERS.values()), "2019-01-01"),
        "CXMT vs incumbents": lambda: data.get_close_prices(
            [CXMT_TICKER] + [COMPANIES[m] for m in ("Micron", "SK hynix", "Samsung")], "2026-07-01"),
    }
    # Research Lab: long history for cycle detection, and the explorer's default pair.
    for m in ("Micron", "SK hynix", "Samsung"):
        jobs[f"{m} long history"] = lambda t=COMPANIES[m]: data.get_close_prices([t], "2000-01-01")
    jobs["explorer default (MU, NVDA)"] = lambda: data.get_close_prices(["MU", "NVDA"], "2020-01-01")
    for name, t in COMPANIES.items():
        jobs[f"{name} financials"] = lambda t=t: data.get_quarterly_financials(t)
    for name, t in HYPERSCALERS.items():
        jobs[f"{name} capex"] = lambda t=t: data.get_quarterly_capex(t)
    for sid in FRED_SERIES:
        jobs[f"FRED {sid}"] = lambda sid=sid: data.get_fred_series(sid)

    failed = 0
    for name, job in jobs.items():
        result = job()
        ok = result is not None and len(result) > 0
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {name}")

    print("\nCurated datasets:")
    for _, r in curated.freshness().iterrows():
        flag = "DUE " if r["status"] == "update due" else "ok  "
        note = f"  ({r['note']})" if r["note"] else ""
        print(f"{flag}  {r['file']:<30} latest {r['latest']}  next expected {r['next_expected']}{note}")

    if "--snapshot" in sys.argv:
        print(f"\nSnapshot: wrote {data.write_snapshot()} files to data/snapshot/")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
