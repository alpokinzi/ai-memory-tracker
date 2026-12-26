"""Retail RAM price tracker: scrapes UK retailer product pages for DDR4/DDR5 kits.

How it works
- Products to track live in data/retail/products.csv (one row per retailer listing).
- Each page is fetched politely: robots.txt is respected, requests are spaced out,
  and a normal run is once a day.
- Prices are read from the structured data retailers publish for search engines
  (schema.org JSON-LD, microdata, meta tags), which is far more stable than
  scraping visible text. A price outside a sane range is rejected, never stored.
- Every observation is appended to a SQLite database (data/retail/prices.db)
  with a UTC timestamp, so history builds up run by run.

Run:  python -m tracker.retail          (scrape everything and save)
      python -m tracker.retail --check  (scrape and print results, save nothing)
"""
from __future__ import annotations

import json
import logging
import random
import re
import sqlite3
import sys
import time
from urllib import robotparser
from urllib.parse import urlparse

import pandas as pd
import requests

from .config import ROOT

log = logging.getLogger(__name__)

RETAIL_DIR = ROOT / "data" / "retail"
PRODUCTS_CSV = RETAIL_DIR / "products.csv"
MANUAL_CSV = RETAIL_DIR / "manual_prices.csv"
DB_PATH = RETAIL_DIR / "prices.db"
TARGETS_CSV = RETAIL_DIR / "targets.csv"
ALERTS_MD = RETAIL_DIR / "alerts.md"

# Signal thresholds
DROP_PCT = 0.05        # 5% below the 30-day median = price drop
MIN_OBS = 3            # need at least this many days of prices for a signal

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/124.0 Safari/537.36 AIMemoryTracker/1.0 (student research project)")
PRICE_RANGE_GBP = (10, 2000)   # anything outside this is a parsing error, not a price
DELAY_S = (2.0, 4.0)           # pause between requests

_SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    ts_utc     TEXT NOT NULL,
    listing_id TEXT NOT NULL,
    price_gbp  REAL,
    in_stock   INTEGER,
    status     TEXT NOT NULL,      -- ok / no_price / blocked / error
    method     TEXT,               -- how the price was found (jsonld, microdata, meta, ...)
    detail     TEXT
);
CREATE INDEX IF NOT EXISTS idx_obs_listing ON observations (listing_id, ts_utc);
"""


# --------------------------------------------------------------------------- catalogue
def load_products() -> pd.DataFrame:
    df = pd.read_csv(PRODUCTS_CSV)
    df["listing_id"] = df["product_id"] + "@" + df["retailer"].str.lower().str.replace(" ", "")
    return df


# --------------------------------------------------------------------------- price extraction
def _to_float(v) -> float | None:
    if v is None:
        return None
    s = re.sub(r"[^\d.,]", "", str(v)).replace(",", "")
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _walk(node):
    """Yield every dict inside a JSON-LD structure (handles @graph and nested lists)."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _from_jsonld(soup) -> tuple[float | None, str | None, bool | None]:
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for d in _walk(data):
            t = d.get("@type")
            types = t if isinstance(t, list) else [t]
            if not any(x in ("Offer", "AggregateOffer") for x in types):
                continue
            price = _to_float(d.get("price") or d.get("lowPrice"))
            if price is None and isinstance(d.get("priceSpecification"), dict):
                price = _to_float(d["priceSpecification"].get("price"))
            if price is None:
                continue
            avail = str(d.get("availability", ""))
            stock = None if not avail else ("InStock" in avail or "LimitedAvailability" in avail)
            return price, d.get("priceCurrency"), stock
    return None, None, None


def _from_microdata(soup) -> float | None:
    el = soup.find(attrs={"itemprop": "price"})
    if el is None:
        return None
    return _to_float(el.get("content") or el.get_text())


def _from_meta(soup) -> float | None:
    for prop in ("product:price:amount", "og:price:amount"):
        el = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if el and el.get("content"):
            return _to_float(el["content"])
    return None


def _from_amazon(soup) -> float | None:
    el = soup.select_one("#corePrice_feature_div .a-offscreen, #corePriceDisplay_desktop_feature_div .a-offscreen")
    return _to_float(el.get_text()) if el else None


def extract_price(html: str) -> dict:
    """Best-effort price from a product page. Returns price, currency, in_stock and the method used."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    price, currency, stock = _from_jsonld(soup)
    method = "jsonld"
    for fn, name in [(_from_microdata, "microdata"), (_from_meta, "meta"), (_from_amazon, "amazon")]:
        if price is not None:
            break
        price, method = fn(soup), name
    if price is None:
        return {"price": None, "currency": None, "in_stock": None, "method": None}
    if stock is None:  # fall back to common out-of-stock wording on the page
        text = soup.get_text(" ", strip=True).lower()
        stock = not any(w in text for w in ("out of stock", "currently unavailable", "sold out"))
    return {"price": price, "currency": currency or "GBP", "in_stock": stock, "method": method}


def is_valid(price: float | None, currency: str | None) -> bool:
    return price is not None and (currency in (None, "GBP")) and PRICE_RANGE_GBP[0] <= price <= PRICE_RANGE_GBP[1]


# --------------------------------------------------------------------------- fetching
_robots: dict[str, robotparser.RobotFileParser | None] = {}


def allowed_by_robots(url: str) -> bool:
    host = urlparse(url).scheme + "://" + urlparse(url).netloc
    if host not in _robots:
        rp = robotparser.RobotFileParser()
        try:
            r = requests.get(host + "/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=(8, 10))
            rp.parse(r.text.splitlines() if r.ok else [])
            _robots[host] = rp
        except requests.RequestException:
            _robots[host] = None  # unreachable robots.txt: treat as allowed, like most crawlers
    rp = _robots[host]
    return True if rp is None else rp.can_fetch(USER_AGENT, url)


def scrape_listing(url: str) -> dict:
    """Fetch one product page and extract its price. Never raises."""
    if not allowed_by_robots(url):
        return {"status": "blocked", "detail": "disallowed by robots.txt"}
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}, timeout=(8, 15))
    except requests.RequestException as exc:
        return {"status": "error", "detail": type(exc).__name__}
    if r.status_code in (403, 429, 503):
        return {"status": "blocked", "detail": f"HTTP {r.status_code}"}
    if not r.ok:
        return {"status": "error", "detail": f"HTTP {r.status_code}"}
    got = extract_price(r.text)
    if not is_valid(got["price"], got["currency"]):
        detail = "no price found" if got["price"] is None else f"rejected {got['price']} {got['currency']}"
        return {"status": "no_price", "detail": detail}
    return {"status": "ok", "price_gbp": got["price"], "in_stock": got["in_stock"], "method": got["method"]}


# --------------------------------------------------------------------------- storage
def _connect() -> sqlite3.Connection:
    RETAIL_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(_SCHEMA)
    return con


def save(results: list[dict]) -> None:
    with _connect() as con:
        con.executemany(
            "INSERT INTO observations VALUES (:ts_utc, :listing_id, :price_gbp, :in_stock, :status, :method, :detail)",
            [{"price_gbp": None, "in_stock": None, "method": None, "detail": None} | r for r in results],
        )


def run(save_results: bool = True, progress=None) -> pd.DataFrame:
    """Scrape every listing once. `progress(i, n, name)` is called before each page (for UI bars)."""
    products = load_products()
    ts = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
    results = []
    for i, p in enumerate(products.itertuples(), start=1):
        if progress:
            progress(i, len(products), f"{p.name} @ {p.retailer}")
        res = scrape_listing(p.url)
        results.append({"ts_utc": ts, "listing_id": p.listing_id} | res)
        if i < len(products):
            time.sleep(random.uniform(*DELAY_S))
    if save_results:
        save(results)
    return pd.DataFrame(results)


def history() -> pd.DataFrame:
    """All successful observations (scraped + manual), joined to the catalogue."""
    frames = []
    if DB_PATH.exists():
        with _connect() as con:
            frames.append(pd.read_sql("SELECT ts_utc, listing_id, price_gbp, in_stock FROM observations "
                                      "WHERE status = 'ok'", con).assign(source="scraped"))
    if MANUAL_CSV.exists():
        m = pd.read_csv(MANUAL_CSV)
        if not m.empty:
            m["listing_id"] = m["product_id"] + "@" + m["retailer"].str.lower().str.replace(" ", "")
            frames.append(m.rename(columns={"date": "ts_utc"})[["ts_utc", "listing_id", "price_gbp"]]
                          .assign(in_stock=None, source="manual"))
    if not frames:
        return pd.DataFrame()
    h = pd.concat(frames, ignore_index=True)
    h["ts"] = pd.to_datetime(h["ts_utc"], utc=True, format="mixed").dt.tz_convert(None)
    h["date"] = h["ts"].dt.normalize()
    cat = load_products()
    return h.merge(cat, on="listing_id", how="inner").sort_values("ts")


def last_run_status() -> pd.DataFrame:
    """Result of the most recent scrape for each listing (ok or why it failed)."""
    if not DB_PATH.exists():
        return pd.DataFrame()
    with _connect() as con:
        df = pd.read_sql("SELECT * FROM observations WHERE ts_utc = (SELECT MAX(ts_utc) FROM observations)", con)
    return df.merge(load_products()[["listing_id", "name", "retailer"]], on="listing_id", how="left")


# --------------------------------------------------------------------------- analysis
def daily_best(h: pd.DataFrame) -> pd.DataFrame:
    """Cheapest price per product per day across retailers, with £/GB."""
    if h.empty:
        return h
    d = (h.sort_values("price_gbp").groupby(["date", "product_id"], as_index=False).first())
    d["gbp_per_gb"] = d["price_gbp"] / d["capacity_gb"]
    return d


def change_over(best: pd.DataFrame, days: int) -> pd.Series:
    """% change in each product's best price vs the closest day at least `days` ago."""
    out = {}
    for pid, g in best.groupby("product_id"):
        g = g.set_index("date")["price_gbp"].sort_index()
        past = g[g.index <= g.index[-1] - pd.Timedelta(days=days)]
        out[pid] = g.iloc[-1] / past.iloc[-1] - 1 if len(past) else float("nan")
    return pd.Series(out, dtype=float)


def generation_index(best: pd.DataFrame) -> pd.DataFrame:
    """Median £/GB per generation per day, the headline DDR4 vs DDR5 comparison."""
    if best.empty:
        return pd.DataFrame()
    return best.pivot_table(index="date", columns="generation", values="gbp_per_gb", aggfunc="median").sort_index()


# --------------------------------------------------------------------------- signals
def load_targets() -> pd.Series:
    """Your own 'tell me when it's below £X' prices, from data/retail/targets.csv."""
    if not TARGETS_CSV.exists():
        return pd.Series(dtype=float)
    t = pd.read_csv(TARGETS_CSV, comment="#").dropna(subset=["target_gbp"])
    return t.set_index("product_id")["target_gbp"].astype(float)


def signals(best: pd.DataFrame) -> pd.DataFrame:
    """One row per kit: latest best price, how it compares with its recent history, and a signal.

    new low     cheapest it has been since tracking began
    price drop  at least 5% below its 30-day median
    price rise  at least 5% above its 30-day median
    stable      within 5% of its 30-day median
    """
    if best.empty:
        return pd.DataFrame()
    targets = load_targets()
    rows = []
    for pid, g in best.sort_values("date").groupby("product_id"):
        s = g.set_index("date")["price_gbp"]
        now, last = s.iloc[-1], g.iloc[-1]
        recent = s[s.index >= s.index[-1] - pd.Timedelta(days=30)]
        med = recent.median()
        vs_med = now / med - 1
        if len(s) < MIN_OBS:
            sig = "not enough history"
        elif now < s.iloc[:-1].min():
            sig = "new low"
        elif vs_med <= -DROP_PCT:
            sig = "price drop"
        elif vs_med >= DROP_PCT:
            sig = "price rise"
        else:
            sig = "stable"
        target = targets.get(pid, float("nan"))
        rows.append({
            "product_id": pid, "name": last["name"], "generation": last["generation"],
            "price_gbp": now, "retailer": last["retailer"], "url": last["url"],
            "median_30d": med, "vs_median": vs_med, "low_ever": s.min(), "high_ever": s.max(),
            "days": len(s), "signal": sig, "target_gbp": target,
            "below_target": bool(pd.notna(target) and now <= target),
        })
    return pd.DataFrame(rows)


def new_drops(best: pd.DataFrame) -> pd.DataFrame:
    """Kits whose signal turned to 'price drop'/'new low' on the latest day (used for alerts),
    or that just went below your target price."""
    if best.empty or best["date"].nunique() < 2:
        return pd.DataFrame()
    now = signals(best)
    before = signals(best[best["date"] < best["date"].max()])
    hot = {"price drop", "new low"}
    was = before.set_index("product_id")
    out = []
    for _, r in now.iterrows():
        prev = was.loc[r["product_id"]] if r["product_id"] in was.index else None
        became_hot = r["signal"] in hot and (prev is None or prev["signal"] not in hot)
        crossed = r["below_target"] and (prev is None or not prev["below_target"])
        if became_hot or crossed:
            out.append(r)
    return pd.DataFrame(out)


def market_signal(sig: pd.DataFrame, next_q_contract_mid: float | None) -> tuple[str, str]:
    """Overall rule-based 'buy now or wait' reading from shop prices plus the contract-price outlook."""
    known = sig[sig["signal"] != "not enough history"] if not sig.empty else sig
    if known.empty:
        return "Too early to say", "Not enough price history yet. Signals appear after a few days of checks."
    up = (known["signal"] == "price rise").sum()
    down = known["signal"].isin(["price drop", "new low"]).sum()
    rising_contract = next_q_contract_mid is not None and next_q_contract_mid > 0
    if down > up and not rising_contract:
        return "Good time to buy", f"{down} of {len(known)} kits are below their recent prices and contract prices aren't rising."
    if down > up:
        return "Dips available, but prices are trending up", (
            f"{down} of {len(known)} kits are cheaper than usual right now, but the contract prices PC makers pay are "
            f"forecast to rise {next_q_contract_mid:+.0f}% this quarter, so dips may not last.")
    if up > down and rising_contract:
        return "Prices rising: buying sooner may beat waiting", (
            f"{up} of {len(known)} kits are above their recent prices and contract prices are forecast to rise "
            f"{next_q_contract_mid:+.0f}%. Shop prices usually follow with a lag.")
    if up > down:
        return "Prices rising", f"{up} of {len(known)} kits are above their recent prices."
    note = (f" Contract prices PC makers pay are forecast to rise {next_q_contract_mid:+.0f}% this quarter, "
            "which usually reaches shops a few months later." if rising_contract else "")
    return "Prices steady", f"As many kits are rising as falling, and most are within 5% of their 30-day average.{note}"


def write_alerts(best: pd.DataFrame) -> int:
    """Write data/retail/alerts.md listing new drops (the GitHub job turns it into an email). Returns count."""
    d = new_drops(best)
    if ALERTS_MD.exists():
        ALERTS_MD.unlink()
    if d.empty:
        return 0
    lines = ["New RAM price drops found by the AI Memory Tracker:", ""]
    for _, r in d.iterrows():
        why = "below your target of £%.2f" % r["target_gbp"] if r["below_target"] else r["signal"]
        lines.append(f"- **{r['name']}**: £{r['price_gbp']:.2f} at {r['retailer']} ({why}; "
                     f"{r['vs_median']:+.0%} vs 30-day median) [link]({r['url']})")
    ALERTS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(d)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    check = "--check" in sys.argv
    df = run(save_results=not check,
             progress=lambda i, n, name: print(f"[{i}/{n}] {name}", flush=True))
    print()
    print(df[["listing_id", "status", "price_gbp", "method", "detail"]].to_string(index=False))
    ok = (df["status"] == "ok").sum()
    print(f"\n{ok}/{len(df)} listings priced" + ("" if check else f", saved to {DB_PATH.name}"))
    if not check:
        n = write_alerts(daily_best(history()))
        print(f"{n} new price drop alert(s)" + (f", written to {ALERTS_MD.name}" if n else ""))
