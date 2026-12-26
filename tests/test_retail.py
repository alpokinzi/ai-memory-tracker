"""Retail scraper: price extraction, validation, storage and the analysis helpers (no network)."""
import pandas as pd
import pytest

from tracker import retail

JSONLD = """<script type="application/ld+json">{"@graph":[{"@type":"Product","offers":
{"@type":"Offer","price":"89.99","priceCurrency":"GBP","availability":"https://schema.org/InStock"}}]}</script>"""


def test_jsonld_price_and_stock():
    got = retail.extract_price(JSONLD)
    assert got == {"price": 89.99, "currency": "GBP", "in_stock": True, "method": "jsonld"}


def test_fallbacks_and_out_of_stock_wording():
    assert retail.extract_price('<meta property="product:price:amount" content="104.50"><p>Out of stock</p>') == \
        {"price": 104.5, "currency": "GBP", "in_stock": False, "method": "meta"}
    assert retail.extract_price('<span itemprop="price" content="1,249.00"></span>')["price"] == 1249.0
    assert retail.extract_price("<p>nothing here</p>")["price"] is None


def test_validation_rejects_nonsense():
    assert retail.is_valid(89.99, "GBP")
    assert not retail.is_valid(2.5, "GBP")       # a parsing slip, e.g. "2x16GB"
    assert not retail.is_valid(89.99, "USD")
    assert not retail.is_valid(None, None)


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(retail, "DB_PATH", tmp_path / "prices.db")
    monkeypatch.setattr(retail, "RETAIL_DIR", tmp_path)
    monkeypatch.setattr(retail, "MANUAL_CSV", tmp_path / "none.csv")
    return tmp_path


def test_save_history_and_analysis(tmp_db):
    cat = retail.load_products()
    d4 = cat[cat["generation"] == "DDR4"].iloc[0]
    d5 = cat[cat["generation"] == "DDR5"].iloc[0]
    rows = []
    for day, p4, p5 in [("2026-11-01", 50.0, 100.0), ("2026-12-01", 60.0, 120.0)]:
        rows += [{"ts_utc": f"{day}T08:00:00+00:00", "listing_id": d4.listing_id, "price_gbp": p4,
                  "in_stock": 1, "status": "ok", "method": "jsonld"},
                 {"ts_utc": f"{day}T08:00:00+00:00", "listing_id": d5.listing_id, "price_gbp": p5,
                  "in_stock": 1, "status": "ok", "method": "jsonld"},
                 {"ts_utc": f"{day}T08:00:00+00:00", "listing_id": "x@nowhere", "status": "blocked",
                  "detail": "HTTP 403"}]
    retail.save(rows)
    h = retail.history()
    assert len(h) == 4  # blocked rows and unknown listings are excluded
    best = retail.daily_best(h)
    assert best["gbp_per_gb"].notna().all()
    assert retail.change_over(best, 30)[d4.product_id] == pytest.approx(0.2)
    gi = retail.generation_index(best)
    assert list(gi.columns) == ["DDR4", "DDR5"] and len(gi) == 2
    assert len(retail.last_run_status()) == 3


def _best(prices, pid="corsair-32-ddr5-6000"):
    cat = retail.load_products().drop_duplicates("product_id").set_index("product_id").loc[pid]
    d = pd.DataFrame({"date": pd.date_range("2026-11-01", periods=len(prices)), "product_id": pid,
                      "price_gbp": prices})
    for c in ["name", "generation", "capacity_gb", "retailer", "url"]:
        d[c] = cat[c]
    d["gbp_per_gb"] = d["price_gbp"] / d["capacity_gb"]
    return d


@pytest.mark.parametrize("prices, expected", [
    ([100, 100, 100, 100, 90], "new low"),
    ([100, 80, 100, 100, 92], "price drop"),
    ([100, 100, 100, 100, 110], "price rise"),
    ([100, 101, 99, 100, 101], "stable"),
    ([100, 90], "not enough history"),
])
def test_signal_rules(prices, expected, monkeypatch):
    monkeypatch.setattr(retail, "TARGETS_CSV", retail.RETAIL_DIR / "missing.csv")
    assert retail.signals(_best(prices))["signal"].iloc[0] == expected


def test_new_drops_only_fire_once(monkeypatch):
    monkeypatch.setattr(retail, "TARGETS_CSV", retail.RETAIL_DIR / "missing.csv")
    assert len(retail.new_drops(_best([100, 100, 100, 100, 90]))) == 1       # just dropped
    assert len(retail.new_drops(_best([100, 100, 100, 90, 89]))) == 0        # was already a drop yesterday


def test_target_price(tmp_path, monkeypatch):
    t = tmp_path / "targets.csv"
    t.write_text("product_id,target_gbp\n# comment\ncorsair-32-ddr5-6000,95\n")
    monkeypatch.setattr(retail, "TARGETS_CSV", t)
    s = retail.signals(_best([100, 100, 100, 94]))
    assert s["below_target"].iloc[0]


def test_market_signal_wording():
    sig = pd.DataFrame({"signal": ["price rise", "price rise", "stable"]})
    head, _ = retail.market_signal(sig, 12.0)
    assert "rising" in head.lower()
    assert retail.market_signal(pd.DataFrame({"signal": ["not enough history"]}), None)[0] == "Too early to say"
