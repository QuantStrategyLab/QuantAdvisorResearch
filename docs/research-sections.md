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
| `stock_section` | Stock watchlist cards (reasons with sources, risks, horizon), pool, feeds, breadth defense. |
| `data_provenance` | Per-symbol source, warning, bar count, last bar date, `degraded` flag. |

The site page also shows `Published at`, stamped when the static site is written.

## Page text

The site headline and standfirst come from fixed rules in `research_desk.py`; no model writes them.

- Headline: the sector with primary rank 1, and where the shadow model ranks it. A gap of four
  or more ranks reads "but", a smaller one "and". With no positive trend it says so.
- Three opening sentences (`plain_summary.py`): what the screen found, what that means and what it
  does not mean. They follow the headline rules, count only funds with a full year of prices, and say
  so when no sector gained, when funds could not be compared, or when a supplied input is missing or stale.
- Note below them: benchmark against its 200-day average, share of the stock pool above theirs, number
  of watchlist stocks, and how many lack a filing or official item.
- Stock table: figures are read back from the recorded reason texts. A missing figure is `n/a`.
  Phones show three columns and "Watch for"; the open row holds the rest.
- Age of an issue (`issue_validity.py`): `expires_at` stays seven days after the build. For three more
  days the page says that the next issue is due; after that it warns that the issue is old. Display only.
- Inputs that were not part of the run (`not_provided`) are not listed or counted as missing.

The pages load only files published next to them, including the fonts and their licences.

## Method

- 12-month TSMOM: close-to-close return over 252 trading days. Fewer than 252 days
  gives `rank_status = insufficient_history` and no rank or watchlist entry.
- ETF shadow model: residual momentum against SPY, ranked only with the full lookback.
- ETF screen watchlist: top 3 ETFs with a positive full-lookback return. It is a screen result,
  not a buy list.
- Returns ignore trading costs and taxes.

## Stock section

See [stock-module.md](stock-module.md): pool, collectors, scoring, card fields and the snapshot access gap.

## Failure and degradation

- Run fails: SPY has no data, fewer than 8 of 11 ETFs or fewer than 15 pool stocks have data.
- Run succeeds with notes: cache fallback, proxy use, or a missing symbol. These appear
  under "Method and data quality".
