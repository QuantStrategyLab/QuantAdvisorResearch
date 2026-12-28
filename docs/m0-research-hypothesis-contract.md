# M0 research hypotheses and weekly snapshot

The [weekly review](../.github/workflows/weekly_advisory_review.yml) reads
`advisory_report_<as_of>.json` from `data/output/weekly_advisory_review/`
and writes `m0_research_source_snapshot_<as_of>.json` beside it. Both files
go into the `weekly-model-recommendations` artifact. The same offline
conversion is available through `qar-build-m0-source-snapshot` with
`--report` and `--output-json`.

## Hypotheses

The [adapter](../src/quant_advisor_research/m0_research_hypothesis.py)
validates a [v5 or v6 report](advisory-contract.md). It creates one
`asset_idea` for each symbol in the base `recommendations` list. Duplicate
symbols fail validation. The list can include symbols outside the public
leaders. Stock cards are a separate part of the report.

Each `qsl.m0_research_hypothesis.v1` record has a digest-derived
`hypothesis_id`, a subject, research context, evidence counts and provenance.
It carries the report date, generation time and a seven-day expiry. The
adapter derives expiry for v5 and checks the recorded expiry for v6.
Treat expired hypotheses as stale.

The contract requires `authority = research_only`, `no_order = true` and
`permitted_next_step = research_validation_only`. The validator checks
exact keys at each level and rejects execution, account, allocation and
routing fields. Report prose, scores and source paths stay out of the record.

## Snapshot and console handoff

The [snapshot producer](../src/quant_advisor_research/m0_research_source_snapshot.py)
emits `qsl_m0_research_source_snapshot.v1` with `source_id`
`quant-advisor-research`. A valid snapshot has `data_status = ready`, an
empty `errors` list and at most 500 hypotheses sorted by ID. Each hypothesis
must match the report digest and generation time. `computed_at` equals
`generated_at`, including on replay. Invalid reports fail conversion.

QuantRuntimeSettings runs the publisher separately. Its
`publish-m0-research-ledger.yml` schedule looks for a successful weekly run
on main within the last 12 hours. Manual replay requires a specific run ID.
The publisher checks the run and artifact, extracts one dated snapshot and
submits a research ledger to the console. This repository has no console
write step.
