# Research publishing

QuantAdvisorResearch builds public research for readers. It has no broker
connection, account inputs or trading authority. The site and RSS feed carry
the results. The publisher sends no push notifications.

## Scheduled builds

GitHub Actions runs the following jobs in UTC. Each also supports manual dispatch.

- Saturday at 11:45, [standalone smoke](../.github/workflows/cross_repo_smoke.yml) builds a local site with synthetic prices.
- Sunday at 12:30, [weekly review](../.github/workflows/weekly_advisory_review.yml) uploads the report and [M0 snapshot](m0-research-hypothesis-contract.md). A manual run can also publish the site with `publish_site`.
- Sunday at 13:00, [site publication](../.github/workflows/publish_advisory_site.yml) builds a separate weekly report, recovers available history and deploys the site to GitHub Pages.
- On the first of each month at 13:20, [monthly review](../.github/workflows/monthly_advisory_review.yml) uploads a report and review. A manual run can supply `previous_report_path` for comparison.

The weekly cutoff is the last fully closed Saturday. The monthly cutoff is
the last day of the previous month. The smoke job defaults to yesterday.
An explicit `as_of` must have ended in UTC.

## Screens and data quality

Without a political events or watchlist CSV, the artifact builder loads
public daily prices for SPY, 11 US sector ETFs and the [stock pool](stock-module.md).
Scheduled builds cache prices and first-seen event times in `.cache/market-data`.
A new standalone build requires bars for SPY, at least eight sector ETFs and
at least 15 stocks. These minimums measure coverage. Ranking needs more history.

The primary screen measures each ETF's return over 252 trading intervals
using 253 closes. Only positive returns receive a momentum rank. The first
three form the ETF watchlist. A shorter series gets `insufficient_history`
and an empty series gets `no_data`. A second ranking compares residual
momentum against SPY over a full set of matching intervals.

In `research_sections`, `report_as_of` identifies the period and `data_as_of`
is the latest price date across symbols. Check `data_provenance.symbols` for
each symbol's source, bar count, last date and warning. Missing prices,
fallback sources and warnings appear in `data_provenance.degraded`.

## Publication and recovery

The builder writes a dated [report and manifest](advisory-contract.md) and
a separate top-three export. It reuses an existing report for the same date
unless given `--overwrite-existing`. Site builds recover prior reports from
`reports_index.json` when `--recover-site-archive` is set. They require a valid
current report, skip invalid history and reject conflicting output names.
The site includes `index.html`, `archive.html`, report pages, JSON and `feed.xml`.

The home page prefers the newest unexpired issue, falling back to the newest
issue available. For three days after expiry the page says a replacement is
due. It then warns that the issue is old. This display rule never extends expiry.

[Frontend republishing](../.github/workflows/republish_advisory_frontend.yml)
runs on main by manual dispatch or on selected renderer and workflow changes.
It validates the published index and reports, preserves the report JSON bytes
and renders the archive again without fetching new market data.
