# QuantAdvisorResearch

Research publishing system that turns public web and RSS evidence into traceable advisory reports.

## Status

Experimental. Use at your own risk. This project is not financial advice and
does not guarantee any trading result. Its outputs are research evidence, not
trading instructions.

## What this is

QuantAdvisorResearch is a reading-only research desk, like a markets section. Each week it
publishes a sector-ETF momentum screen and a multi-indicator stock watchlist (events, theme momentum, quant base, price confirmation) as a static
site and RSS feed, plus a monthly follow-up review. It is deterministic, uses free public
price data and makes no LLM calls. It is isolated from the trading systems and is meant to
be read, not to drive trades. See [`docs/research-sections.md`](docs/research-sections.md).

## What this is not

It does not place broker orders. It does not change allocations. It does not
produce automatic trading instructions or auto-approvals, and its reports are
not investment advice.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m pip install -e '.[test]'
python -m pytest -q
```

The build and publish entry points print usage and required arguments when run
with `--help`:

```bash
qar-build-advisory-artifacts --help
qar-build-advisory-report --help
qar-publish-advisory-site --help
```

## Configuration

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `MARKET_DATA_PROXY_URLS` | No | none | Repository variable: optional public proxies for free price fetches. |
| `MARKET_DATA_PROXY_POOL_URL` | No | none | Repository variable: optional text URL listing proxies. |

There is no push notification channel. Read the published site or RSS feed.
Report contracts live in [`docs/advisory-contract.md`](docs/advisory-contract.md) and the
design in [`docs/system-design.md`](docs/system-design.md).

## Repository layout

```
src/        library code and command implementations
scripts/    command-line helpers
docs/       design notes and output contracts
examples/   sample inputs
data/       local working output
tests/      unit and contract tests
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). AI assistants and maintainers also follow [AGENTS.md](AGENTS.md).

## Security

See [SECURITY.md](SECURITY.md). Do not open a public issue for a vulnerability.
Keep credentials, private data, and external service tokens out of Git and logs.

## License

MIT. See [LICENSE](LICENSE).
