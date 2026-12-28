# QuantAdvisorResearch

QuantAdvisorResearch publishes a weekly sector ETF screen, a stock watchlist
and a monthly review. Readers can follow the static site or its RSS feed.

## Status

The reports are experimental research for a general audience. They provide
no investment advice or guarantee of future results.

## What this is

Software runs one portfolio. The core follows frozen monthly fund allocation
rules called V2 in code. Two small, fixed shares go to intraday trading and
one trend-following fund. The intraday component uses leveraged ETFs to go
long or short the Nasdaq 100 and closes its positions every evening.

This repository supplies public research alongside that portfolio. The weekly
job also produces a read-only research snapshot for the settings console.

## What this is not

Never connect this publisher to a broker, read account data, set portfolio
weights, submit orders or authorize trades. A deterministic gate controls
each component's lane. Off disables it, shadow records only, paper uses
the broker's practice account and live permits real trading. AI review
is advisory.

## Quick start

Use Python 3.11 or newer in a virtual environment. Run from the repository root.

```bash
python -m pip install -e '.[test]'
python -m pytest -q
```

Build a local report and site with synthetic prices. Leave the optional
snapshot and model settings unset. Use a closed UTC date and a fresh directory.

```bash
qar-run-cross-repo-smoke --as-of 2026-06-20 --work-dir data/output/smoke
```

Open `data/output/smoke/site/index.html`. The report and manifest are in
`data/output/smoke/artifacts/`. The smoke command does not deploy anything.

## Configuration

`qar-build-advisory-artifacts --help` lists the inputs for a regular build.
It fetches public data by default. The scheduled jobs can use the repository
variables `MARKET_DATA_PROXY_URLS` and `MARKET_DATA_PROXY_POOL_URL` for price
requests. Weekly builds also accept an optional `QAR_R1000_SNAPSHOT` CSV.

## Architecture

The [system design](docs/system-design.md) explains how public prices and
feeds become reports, reviews and site pages. See the [documentation index](docs/README.md)
for the report and M0 contracts.

## Repository layout

`src/quant_advisor_research/` contains the package and CLI implementations.
`scripts/` contains workflow entry points. Tests use `examples/` and
`tests/fixtures/`. Local inputs and outputs belong under `data/`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

## Security

Report vulnerabilities privately using [SECURITY.md](SECURITY.md).
Keep credentials, private records and raw licensed data out of Git and logs.

## License

MIT. See [LICENSE](LICENSE).
