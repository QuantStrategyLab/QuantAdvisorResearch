# Research Sections

Reading-only sections published in every standalone report (`report["research_sections"]`).
Code: `src/quant_advisor_research/research_sections.py`, `research_render.py`.

Disclaimer, shown on the page, Markdown and RSS: "Research only, not investment advice, not a trading instruction".

## Fields

| Field | Meaning |
|---|---|
| `data_as_of` | Date of the latest price bar used. |
| `report_as_of` | Report period (last fully closed Saturday). |
| `generated_at` | UTC time the report was built. |
| `execution_allowed` | Always `false`. |
| `etf_section` | Sector ETF screen entries, watchlist, insufficient-history tickers, regime. |
| `stock_section` | Large-cap stock screen entries, watchlist, insufficient-history tickers. |
| `data_provenance` | Per-symbol source, warning, bar count, last bar date, `degraded` flag. |

The site page also shows `Published at`, stamped when the static site is written.

## Method

- 12-month TSMOM: close-to-close return over 252 trading days. Fewer than 252 days
  gives `rank_status = insufficient_history` and no rank or watchlist entry.
- ETF shadow model: residual momentum against SPY, ranked only with the full lookback.
- Screen watchlist: top 5 stocks or top 3 ETFs with a positive full-lookback return.
  It is a screen result, not a buy list.
- Returns ignore trading costs and taxes.

## Stock universe

The stock screen reads no event or watchlist inputs. The universe is fixed in code
(`STOCK_UNIVERSE`): AAPL, MSFT, NVDA, AMZN, GOOGL, META, AVGO, TSLA, BRK-B, JPM, V, MA,
LLY, UNH, JNJ, XOM, CVX, WMT, COST, PG, KO, PEP, HD, ORCL, CRM, ADBE, NFLX, AMD, CSCO, ABBV.
Changing it is a reviewed code change. The list is a present-day selection, so it is
subject to survivorship bias.

## Failure and degradation

- Run fails: SPY has no data, fewer than 8 of 11 ETFs or fewer than 15 of 30 stocks have data.
- Run succeeds with notes: cache fallback, proxy use, or a missing symbol. These appear
  under "Method and data quality".
