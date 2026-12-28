# Research Desk System Design

QuantAdvisorResearch is a reading-only research desk, like a markets section. It publishes
a weekly static site (HTML, JSON, RSS) and a monthly follow-up review. It is isolated from
the quant main line: it never feeds trading configuration, never reads broker data and
never carries execution permission.

## Sections

Every standalone report has two research sections, defined in
[research-sections.md](research-sections.md):

1. Sector ETF momentum screen: 11 US sector ETFs, 12-month time-series momentum (TSMOM)
   with a residual-momentum shadow comparison and a SPY regime read.
2. Stock watchlist observations: a multi-indicator module (events and news, theme momentum,
   Russell 1000 style quant base, price confirmation) over a curated pool. See
   [stock-module.md](stock-module.md).

Both are research views. Cards carry cited reasons, risks, horizon and as-of time. Wording is "screen watchlist" and "observations", never a buy list.
Each page and the RSS items carry the line: "Research only, not investment advice, not a
trading instruction".

## Words on the page

The page uses plain words. The technical terms stay in this document and in the folded details.

| On the page | Technical term |
|---|---|
| Time frame (long, medium, short) | Horizon |
| Minimum score | Score gate or threshold |
| Main screen | Primary model, 12-month time-series momentum (TSMOM) |
| Second model, its score and rank | Residual momentum shadow model: residual score and shadow rank |
| 12 months to a month ago | 12-1 momentum |
| Market breadth is weak | Breadth defense, state `soft_defense` or `hard_defense` |

## Data flow

```text
Yahoo chart (public, free) -> price cache (.cache/market-data) -> deterministic screens
        -> advisory_report_<as_of>.json + .md + manifest -> static site + RSS
```

- No LLM calls, no paid data, no secrets.
- Each symbol keeps its source (`yahoo_chart`, `yahoo_chart_proxy`, `yahoo_chart_cache`,
  `cache`, `unavailable`) and any warning in `research_sections.data_provenance`.
  Degraded symbols are listed on the page.
- `data_as_of` (latest price bar), `report_as_of` (report period), `generated_at` and the
  page-level `Published at` are four separate timestamps.
- An instrument with fewer than the full 252-day lookback is marked `insufficient_history`
  and is not ranked. Partial returns are never shown as 12-month returns.

## Failure policy

Scheduled workflows fail loudly only on real errors: SPY missing, fewer than 8 of 11
ETFs or fewer than 15 pool stocks with price data, or any build error. Individual degraded
symbols do not fail a run; they are reported on the page. There is no Telegram or other
push channel. The reader uses the site or RSS.

## Isolation

- No dependency on QuantPlatformKit trading or execution modules, and no broker data.
- Output is written only under the configured output and site directories.
- `execution_allowed` is `false` in every section, candidate and policy block.
  `tests/test_isolation_guard.py` enforces the import and write boundaries.

## Publishing cadence

- Weekly review: UTC Sunday 12:30 (artifact only).
- Weekly publication: UTC Sunday 13:00 (static site, RSS).
- Monthly review: first day of the month.

`default_weekly_as_of()` selects the last fully closed Saturday.

## Follow-up review

`recommendation_review` measures earlier screen watchlists against SPY after publication.
It states its limits in every output: costs and taxes are ignored, weekly windows overlap
so observations are not independent, the benchmark is SPY price only without risk
adjustment, and the fixed universe can carry survivorship bias. Short and medium horizons
need 10 trading days to mature; long needs 252.

## Legacy path

The event, watchlist and theme-momentum inputs (`--political-events`,
`--political-watchlist`, `--theme-momentum`) still work when supplied manually and produce
the older multi-horizon report. Scheduled workflows do not supply them. All generated text is
English. Older published reports keep their original Chinese passages, and their pages say so.
