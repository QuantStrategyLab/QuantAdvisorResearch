# Advisory artifact contract

The [artifact builder](../src/quant_advisor_research/build_pipeline.py)
writes `advisory_report_<as_of>.json`, a Markdown rendering and a JSON
manifest. See the [v6 fixture](../tests/fixtures/advisory_report_v6.json)
for a minimal example and the [validator](../src/quant_advisor_research/contracts.py)
for required fields and allowed values.

## Report

New reports use `schema_version` `"6"` and `contract_version`
`model_recommendations.v6`. The mode is `model_recommendations` and the
audience is `non_personalized_model_research`. The cadence is `daily`,
`weekly` or `monthly`.

The policy permits non-personalized research only. It sets `execution_allowed`,
`portfolio_allocation_allowed`, `personalized_advice_allowed` and
`account_specific_advice_allowed` to `false`. The validator rejects account
and order fields anywhere in the report, including nested candidates.

### Time and inputs

- `as_of` is the report date. `reference_time` is midnight UTC at the start of the next day.
- `generated_at` must be at or after that cutoff. `expires_at` is exactly seven days later than `generated_at`.
- `freshness.ai_signal` and `freshness.theme_momentum` record the assessment at the fixed cutoff. Stale or invalid context cannot contribute to scoring.
- Readers also accept schema `"5"`. A v5 report must omit `reference_time`, `expires_at`, `freshness` and `input_digest`.

`source_artifacts` records input references. The builder computes `input_digest`
from the political events, political watchlist, AI signal, theme momentum
and market confirmation inputs. Each role maps to the lowercase SHA-256 of
the bytes read, `null` for an omitted input or `"unavailable"` for a tolerated
read failure. When present, `sector_momentum` contributes the digest of its
sorted JSON. The final digest is SHA-256 over the sorted, compact UTF-8 JSON
map. This digest does not cover the stock cards.

`input_checks` describes availability and dates. An input marked
`not_provided` was outside the run. A parsed CSV alone cannot establish
freshness. The `sources` list records public HTTP(S) links from events and
watchlists. Those links have status `unverified` and a null `fetched_at`.
See `summary.data_quality_warnings` for ingestion problems.

### Interpreting the lists

Scheduled reports use `summary.source_mode = standalone_sector_etf`.
The [ETF screen](system-design.md#screens-and-data-quality) supplies the base
`recommendations` list. The separate `research_sections` object holds
`etf_section`, [stock observations](stock-module.md) when available, price
provenance and the research disclaimer. Its schema version is `"1"`.

- `summary.recommendation_count` counts base entries, including lower ratings. Each entry carries a symbol, rating, horizon, evidence and risk notes.
- `final_decisions.recommendations` holds the published leaders. The ETF screen assigns them to the medium horizon. Other positive trends go to `watchlist`. The labels `recommend` and `watch` grant no trading authority.
- `final_decisions.candidate_count` counts evaluated candidates. Read each horizon's `max_score` with its own `threshold` in `horizon_summary`. A null maximum indicates missing ranking evidence.

Supplying event or watchlist CSVs selects the multi-horizon report path.
Its source mode is `fixture` for detected example paths and `operator_supplied`
otherwise. Optional `theme_first_candidates` describe theme evidence.
`overflow_recommendations` keeps qualifying entries beyond the public limit
separate from watchlist entries. An empty list alone cannot establish that
all scores fell below their thresholds.

## Artifact manifest

The default filename is `<output-json>.manifest.json`. The writer checks the
on-disk report against the supplied object and validates it. The manifest
records the report version, producer, source references, summary and policy.
`artifacts.json.sha256` and `artifacts.markdown.sha256` cover the actual files.
The v6 manifest also repeats the report's `input_digest`.

## Reports index

`reports_index.json` has integer `schema_version` 1 and a `reports` array
ordered by descending `as_of`. Each entry requires `as_of`, `cadence`, `html`
and `json`. The [v1 reader](../src/quant_advisor_research/identity_lifecycle.py)
checks the period and filenames, rejects variants and collisions, and ignores
extra entry fields. These bindings are provisional. Frontend republishing
also validates the report bytes and checks the date and cadence.

`recommendation_count` counts public final picks. `horizon_counts` groups
them by primary horizon. Neither counts watchlist or overflow entries.
Only reports without a final decision object fall back to base entries
rated `recommend`.

## Reviews

`--monthly-review` summarizes final picks by horizon. With `--previous-report`
it also compares the two symbol lists. Without a previous report it warns
that month-over-month changes are unavailable.

`--recommendation-review` writes a separate `recommendation_review` artifact
with schema `"2"`. The pipeline uses cached prices and the selected reports.
Site builds can include recovered history. For the standalone ETF screen,
the review follows up to three final picks starting after the generation
date. Short and medium observations need 10 trading intervals to mature,
long observations need 252. Missing data can prevent a comparison with SPY.

The review ignores costs, slippage and taxes. Weekly windows overlap, the
benchmark comparison lacks risk adjustment and a fixed universe can introduce
survivorship bias. These observations do not predict future results.
