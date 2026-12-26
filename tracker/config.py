"""Central configuration: tickers, entity colours, dates and refresh settings."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CURATED_DIR = ROOT / "data" / "curated"
CACHE_DIR = ROOT / "data" / "cache"
# Committed copy of the live data, used when a live fetch fails and there is no
# local cache yet (e.g. a fresh cloud deploy that Yahoo is rate-limiting).
SNAPSHOT_DIR = ROOT / "data" / "snapshot"

# Company -> Yahoo Finance ticker. Non-USD listings are converted to USD with
# the FX_FOR rate (Yahoo "XXX=X" = units of local currency per 1 USD).
COMPANIES = {
    "Micron": "MU",
    "SK hynix": "000660.KS",
    "Samsung": "005930.KS",
    "Nvidia": "NVDA",
    "AMD": "AMD",
    "TSMC": "TSM",
}
FX_FOR = {"000660.KS": "KRW=X", "005930.KS": "KRW=X", "688825.SS": "CNY=X"}

# CXMT listed on the Shanghai STAR Market in July 2026. It is kept out of
# COMPANIES because its short history would distort long-horizon statistics.
CXMT_TICKER = "688825.SS"

MEMORY_MAKERS = ["Micron", "SK hynix", "Samsung"]
AI_COMPUTE = ["Nvidia", "AMD", "TSMC"]

BENCHMARKS = {
    "S&P 500": "^GSPC",
    "Nasdaq 100": "^NDX",
    "PHLX Semiconductor (SOX)": "^SOX",
}

# Hyperscalers whose capex funds AI data centres.
HYPERSCALERS = {"Microsoft": "MSFT", "Alphabet": "GOOGL", "Amazon": "AMZN", "Meta": "META"}

# Fixed entity -> colour mapping. Colour follows the entity, never its rank,
# so filtering a chart never repaints the survivors. Order follows a
# CVD-validated categorical sequence (slots 1-8).
COLORS = {
    "Micron": "#2a78d6",
    "SK hynix": "#eb6834",
    "Samsung": "#1baf7a",
    "CXMT": "#e34948",
    "Nvidia": "#008300",
    "AMD": "#4a3aa7",
    "TSMC": "#eda100",
    "Nanya": "#b04e8c",
    "Others": "#8a8984",
    "Microsoft": "#2a78d6",
    "Alphabet": "#eb6834",
    "Amazon": "#1baf7a",
    "Meta": "#4a3aa7",
    "S&P 500": "#8a8984",
    "Nasdaq 100": "#52514e",
    "PHLX Semiconductor (SOX)": "#8a8984",
}

# FRED series (public CSV endpoint, no API key needed).
FRED_SERIES = {
    "PCU334413334413": "PPI: Semiconductor & related device manufacturing",
    "PCU33443344": "PPI: Semiconductor & other electronic components",
}

# Colours for the supply-chain stages (one per link, validated slots).
STAGE_COLORS = {
    "Hyperscaler capex (4 cos.)": "#4a3aa7",
    "Nvidia Data Center revenue": "#008300",
    "Micron revenue": "#2a78d6",
    "DRAM contract price index": "#eb6834",
}

# The event the whole "AI boom" framing is dated from.
CHATGPT_LAUNCH = pd.Timestamp("2022-11-30")

# How long live data is trusted before refetching. Prices move intraday;
# statements and FRED series change at most monthly.
PRICE_TTL_MINUTES = 5
SLOW_TTL_HOURS = 24

# How long after a curated dataset's latest period the next report normally
# lands. Past this, the sidebar flags the CSV as probably due for an update.
CURATED_RELEASE_LAG_DAYS = {
    "dram_market_share.csv": 160,        # TrendForce ranking ~10 weeks after quarter end
    "dram_contract_price_qoq.csv": 15,   # next-quarter forecast published near quarter start
    "hbm_market_share.csv": 160,
    "quarterly_revenue.csv": 130,        # per company: next results ~4 months after the latest quarter end
    "cxmt_timeline.csv": 120,            # no logged event for 4 months: check the news
}

TRADING_DAYS = 252

# About the author (shown on Home and About). Leave a link empty to hide its button.
AUTHOR = {
    "name": "Zihan",
    "headline": "BSc Economics & Finance · Queen Mary University of London",
    "linkedin": "",   # e.g. "https://www.linkedin.com/in/your-profile"
    "github": "",     # e.g. "https://github.com/your-username"
    "email": "",      # e.g. "you@example.com"
}
