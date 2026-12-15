# Stock Module

Reading-only stock watchlist observations. Code: `stock_config.py`, `stock_events.py`,
`stock_scoring.py`, `stock_section.py`, `r1000_snapshot.py`, `stock_llm.py`. It imports no trading,
broker or account code, writes only to its configured outputs and cache, and keeps
`execution_allowed=false`.

## What was ported

| Source repository | Ported | Where |
|---|---|---|
| PoliticalEventTrackingResearch | Government RSS feeds, alias matching, event typing and direction, dedup by URL, event and confidence weights | `stock_events.py`, `stock_config.py` |
| ResearchSignalContextPipelines | Theme taxonomy, symbol exposure, theme momentum (12-1, 6-1, 3-month, volatility and drawdown penalties, breadth bonus) | `stock_config.py`, `stock_scoring.py` |
| UsEquitySnapshotPipelines | Russell 1000 feature set: `mom_6_1`, `mom_12_1`, `sma200_gap`, `vol_63`, `maxdd_126`, ADV, sector normalisation, breadth defense (0.55 and 0.35) | `stock_scoring.py`, `r1000_snapshot.py` |
| QuantAdvisorResearch (old) | Event weight x source confidence x freshness; 5/20/63-day market confirmation; short, medium, long blend and gates | `stock_scoring.py` |

New collectors: per-company SEC 8-K Atom feeds (items such as 2.02 and 4.02) and per-ticker news
headline feeds. Their entity match is by construction, and every event keeps its source URL and a
first-seen time, stored in `.cache/market-data/stock-events-ledger.json` (restored by the workflow cache).
Only named matches (company name, ticker, product) score; generic phrases never attach an event.

## Scoring

Components in 0..1: source, theme, quant, market, optional AI bias. Horizon blend:
short 0.25 source + 0.30 theme + 0.45 market; medium 0.15 source + 0.40 theme + 0.45 quant, then
0.15 market; long 0.60 long context (AI bias if present, else quant) + 0.20 quant + 0.20 source, then
0.10 market. Gates follow the original rules (thresholds 0.60, 0.52, 0.62). "Screen leader" is the old
"recommend" gate; "Watchlist" is the old "watch" gate. Neither is a buy signal.

## Card

Ticker, name, sector, action label, horizon and window, score, reasons (each with source name, link and
first-seen or computed time), risks (each with a source), themes, and as-of time.

## Pool and the Russell 1000 snapshot gap

UsEquitySnapshotPipelines publishes its snapshot to a private bucket (prefix held in a secret) and to
GitHub Actions artifacts, which need credentials even in a public repository. There is no release, Pages
or other anonymous URL, so scheduled QAR runs cannot read it. Default: a curated pool of about 50 large
caps (`STOCK_POOL`) with the same features computed from public prices. If an operator publishes the
snapshot at a public https URL or local path, set the repository variable `QAR_R1000_SNAPSHOT`; a fresh
(45 days) valid file becomes the quant base and the top 60 names by composite become the pool.

## Dropped

- AI long-horizon signal producer (`post_shadow_signal_request.py`): it needs an external model run and a
  provenance chain through an archived repository. The AI component stays as an optional input
  (`ai_bias`), unused by the schedule.
- Hand-written watchlist theses and manual CSV inputs, the event study, the theme snapshot publisher and
  the Codex review scripts: not needed for a reading-only section.
- `defusedxml`: replaced by stdlib parsing that rejects DOCTYPE and entities, to keep zero dependencies.

## LLM hook (off by default)

`QAR_STOCK_LLM_ENABLED` is off. When enabled later, summaries must go through the unified AI gateway
(class `b_cheap_text`) via an injected client, cite only URLs already on the card, and fail closed.
No provider is called by this repository today.
