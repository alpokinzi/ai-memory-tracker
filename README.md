# AI Memory Tracker

A finance-focused Streamlit dashboard investigating one question:

> **Is AI creating a structural memory bottleneck, or is this just another semiconductor cycle?**

It started when I went to upgrade the RAM in my PC and found prices unusually high. The reason turned out
to be the AI boom. The dashboard traces that chain:

**AI demand → data-centre capex → GPUs → HBM → DRAM supply → RAM prices → Micron / SK hynix / Samsung profits**,
with China's **CXMT** as the supply-side wildcard.

**Live app: [ai-memory-tracker.streamlit.app](https://ai-memory-tracker.streamlit.app)**

## Features

- **Plain-English landing page** that tells the story in four steps, with headline numbers anyone can follow,
  and short "In plain English" notes on every page.
- **RAM Prices (web scraper):** tracks DDR4 and DDR5 kits at UK retailers. Prices are read from the structured
  data shops publish for search engines (schema.org JSON-LD, microdata, meta tags), robots.txt is respected,
  and each run appends to a SQLite database, so you get price history, £/GB, 7- and 30-day changes, a DDR4 vs
  DDR5 comparison, and (once enough history exists) shop prices vs contract prices.
- **Live price strip** on every page: latest price and day change for Micron, SK hynix, Samsung, Nvidia,
  AMD, TSMC and CXMT. It refreshes itself every 60 seconds without reloading the page and shows whether
  each market is open.
- **Fresh data on every visit.** Daily prices are re-fetched after 5 minutes, statements and FRED daily.
  A **Refresh now** button forces a refetch.
- **Evidence board** on the Overview: five signals (prices, AI demand, memory profits, new supply,
  concentration) computed from the data, which update as the data does.
- **Research Lab**: zig-zag cycle detection and overlay of every past upcycle, rolling and lead-lag
  correlation with Nvidia, relative strength vs the SOX index, stocks vs DRAM prices, and a free
  two-ticker explorer.
- **Every curated number has a source and a confidence rating**, shown under each chart.

## Pages

| Page | What it answers |
|---|---|
| **Home** | The story in plain English, headline numbers, live share prices |
| **RAM Prices** | Shop prices for DDR4/DDR5 kits: best price, £/GB, changes, history, vs contract prices |
| **Overview** | Headline KPIs with sparklines, the transmission chain, the evidence board, stock performance since ChatGPT, supplier shares |
| **Memory Market** | DRAM contract-price index (ranges, reported vs forecast), industry revenue, market share (Counterpoint and TrendForce), HHI concentration, HBM share, FRED semiconductor PPI |
| **Companies** | Returns, scorecard (1M to 3Y, CAGR, volatility, Sharpe, max drawdown, beta), rolling volatility, drawdowns, margins, Nvidia Data Center vs Micron revenue |
| **AI Supply Chain** | Hyperscaler capex, each link indexed to a common quarter, return correlations before vs after ChatGPT |
| **CXMT** | Market share, share price since the July 2026 listing, technology gap, capacity estimates, timeline, signals that would change the thesis |
| **Research Lab** | Five hypothesis tests (see above) |
| **About me & method** | Who built it, skills shown, method notes, limits, data inventory |

## Quick start

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt
python -m streamlit run app.py
```

Opens at http://localhost:8501. Run the tests with `python -m pytest` (add `-m "not slow"` to skip the
page-rendering tests).

## RAM price scraper

```bash
python -m tracker.retail --check   # test every listing, save nothing
python -m tracker.retail           # scrape and save to data/retail/prices.db
```

- Add or swap kits in `data/retail/products.csv` (one row per retailer listing).
- Add verified prices by hand (e.g. from old receipts) in `data/retail/manual_prices.csv`.
- The GitHub Actions job runs the scraper every weekday, so history keeps building on the hosted app.
- Shops that block automated access show as `blocked` in the app's "Last check" table; swap them for another
  retailer rather than trying to get around the block.

## Personalise

Edit `AUTHOR` in `tracker/config.py` to add your LinkedIn, GitHub and email. Buttons appear on the About page
once a link is filled in.

## Data

**Live** (Yahoo Finance via `yfinance`, and FRED): daily prices, quarterly income statements, hyperscaler
capex, semiconductor producer prices. Korean and Chinese listings are converted to USD at daily FX rates.
Every fetch is cached in `data/cache/`. If a fetch fails, the last good copy is used, then the committed
snapshot in `data/snapshot/`, and the sidebar says so.

**Curated** (`data/curated/*.csv`) covers data with no free API. Each row has `source` and `confidence`.

| File | Contents | Source |
|---|---|---|
| `dram_contract_price_qoq.csv` | Conventional DRAM contract price change ranges, reported or forecast | TrendForce press releases |
| `dram_market_share.csv` | DRAM revenue share incl. CXMT and Nanya | Counterpoint Research quarterly tracker |
| `dram_market_share_trendforce.csv` | Big-three share and revenue (cross-check) | TrendForce DRAM rankings |
| `dram_industry_revenue.csv` | Total DRAM industry revenue | TrendForce |
| `hbm_market_share.csv` | HBM revenue share | Counterpoint Research |
| `quarterly_revenue.csv` | Nvidia Data Center and Micron revenue | Company results releases / SEC 8-Ks |
| `cxmt_*.csv` | CXMT share, capacity, tech gap, timeline | Counterpoint, TrendForce, Reuters, FT and others |
| `industry_timeline.csv` | Event markers on charts | Various |

**Keeping it current:** the sidebar flags files that are probably due an update (each dataset has an expected
report lag, and forecasts for quarters that have ended are flagged until replaced with reported figures).
Append a row from the new release; no code changes are needed.

## Deployment

Hosted free on [Streamlit Community Cloud](https://streamlit.io/cloud), deployed from this repo. Every push to
`main` redeploys it. `.github/workflows/refresh-snapshot.yml` refreshes the data snapshot every weekday after
the US close, so the app has recent data even if Yahoo rate-limits the cloud server.

## Project layout

```
app.py                 Entry point: sidebar navigation
views/                 One file per page
tracker/
  config.py            Tickers, colours, key dates, refresh settings, report lags
  data.py              Live fetchers + disk cache (TTL, invalidation, stale + snapshot fallback)
  live.py              Live quote strip: quotes, market hours, fallback
  retail.py            RAM price scraper: polite fetching, price extraction, SQLite storage, analysis
  curated.py           CSV loaders, live revenue extension, freshness checks
  analytics.py         Returns, volatility, Sharpe, beta, drawdowns, HHI, lead-lag, zig-zag cycles
  charts.py            Plotly builders (one visual system, no dual axes)
  ui.py                Page header, cached loaders, sidebar status, live strip
data/curated/          Hand-maintained datasets with provenance
data/snapshot/         Committed copy of the live data (fallback)
data/retail/           Tracked RAM listings, manual prices, scraped price history (prices.db)
refresh.py             Prefetch all live data; --snapshot rebuilds data/snapshot/
tests/                 Analytics, curated integrity, cache, live strip, page smoke tests
```

## Method notes

- **Weekly returns for cross-market statistics.** Seoul closes before New York opens, so daily correlations
  between Korean and US stocks are biased down.
- **Cycle detection** uses a zig-zag filter (default 40% swings) on weekly prices, so cycle dates come from
  the data rather than being picked by hand.
- **Different units never share an axis.** They are indexed to a common base or split into separate charts.
- **Margins, not raw revenue,** for cross-company comparison. Samsung's figures are group-wide.

*For research and education. Not investment advice.*
