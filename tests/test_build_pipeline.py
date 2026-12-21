from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from quant_advisor_research.archive_backfill import backfill_site_archive, discover_report_paths
from quant_advisor_research import build_pipeline as build_pipeline_module
from quant_advisor_research.build_pipeline import (
    build_advisory_artifacts,
    default_daily_as_of,
    default_monthly_as_of,
    default_weekly_as_of,
)
from quant_advisor_research.cross_repo_smoke import run_cross_repo_smoke
from quant_advisor_research.time_contract import assess_context_freshness, report_time_bounds


ROOT = Path(__file__).resolve().parents[1]


def example_path(name: str) -> Path:
    return ROOT / "examples" / name


def build_fixture_report(tmp_path: Path, as_of: dt.date) -> Path:
    result = build_advisory_artifacts(
        as_of=as_of,
        cadence="weekly",
        political_events_path=example_path("political_events.example.csv"),
        political_watchlist_path=example_path("political_watchlist.example.csv"),
        ai_signal_path=example_path("research_signal_context.example.json"),
        theme_momentum_path=example_path("theme_momentum_snapshot.example.json"),
        market_confirmation_path=None,
        output_dir=tmp_path / as_of.isoformat(),
        max_candidates=12,
        market_benchmark="SPY",
        market_max_symbols=80,
        market_request_pause_seconds=0,
        market_proxy_list=None,
        market_proxy_urls="",
        market_proxy_pool_url="",
        market_use_network=False,
        market_cache_dir=None,
        market_cache_max_age_days=14,
    )
    return result.report_json


def test_default_as_of_values_use_only_closed_periods() -> None:
    assert default_daily_as_of(dt.date(2026, 6, 20)) == dt.date(2026, 6, 19)
    assert default_weekly_as_of(dt.date(2026, 6, 20)) == dt.date(2026, 6, 13)
    assert default_weekly_as_of(dt.date(2026, 6, 21)) == dt.date(2026, 6, 20)
    assert default_weekly_as_of(dt.date(2026, 6, 24)) == dt.date(2026, 6, 20)
    assert default_monthly_as_of(dt.date(2026, 6, 1)) == dt.date(2026, 5, 31)
    assert default_monthly_as_of(dt.date(2026, 6, 20)) == dt.date(2026, 5, 31)


@pytest.mark.parametrize(
    ("run_date", "expected_as_of"),
    [
        (dt.date(2026, 10, 3), dt.date(2026, 9, 26)),
        (dt.date(2026, 10, 4), dt.date(2026, 10, 3)),
        (dt.date(2026, 1, 3), dt.date(2025, 12, 27)),
        (dt.date(2026, 1, 4), dt.date(2026, 1, 3)),
        (dt.date(2026, 2, 1), dt.date(2026, 1, 31)),
        (dt.date(2026, 11, 1), dt.date(2026, 10, 31)),
    ],
)
def test_weekly_cutoff_keeps_saturday_closed_and_rolls_on_sunday(
    run_date: dt.date, expected_as_of: dt.date
) -> None:
    assert default_weekly_as_of(run_date) == expected_as_of
    generated_at = dt.datetime.combine(run_date, dt.time(12, 30), tzinfo=dt.UTC)
    bounds = report_time_bounds(expected_as_of, generated_at)
    assert bounds.reference_time == dt.datetime.combine(
        expected_as_of + dt.timedelta(days=1), dt.time.min, tzinfo=dt.UTC
    )
    assert bounds.reference_time <= generated_at


def test_sunday_weekly_cutoff_accepts_saturday_context_without_rewriting_its_time() -> None:
    context = {
        "as_of": "2026-10-02",
        "generated_at": "2026-10-03T11:45:00Z",
        "expires_at": "2026-10-09T23:59:59Z",
    }
    for run_date, expected_reason in (
        (dt.date(2026, 10, 3), "as_of_in_future"),
        (dt.date(2026, 10, 4), "fresh"),
    ):
        as_of = default_weekly_as_of(run_date)
        bounds = report_time_bounds(
            as_of, dt.datetime.combine(run_date, dt.time(13), tzinfo=dt.UTC)
        )
        freshness = assess_context_freshness(
            context,
            report_as_of=as_of,
            reference_time=bounds.reference_time,
            report_generated_at=bounds.generated_at,
            max_age_days=7,
        )
        assert freshness.reason == expected_reason
        assert freshness.valid is (expected_reason == "fresh")

    assert context["generated_at"] == "2026-10-03T11:45:00Z"


def test_build_advisory_artifacts_builds_market_report_and_site(tmp_path: Path) -> None:
    result = build_advisory_artifacts(
        as_of=dt.date(2026, 5, 31),
        cadence="weekly",
        political_events_path=example_path("political_events.example.csv"),
        political_watchlist_path=example_path("political_watchlist.example.csv"),
        ai_signal_path=example_path("research_signal_context.example.json"),
        theme_momentum_path=example_path("theme_momentum_snapshot.example.json"),
        market_confirmation_path=None,
        output_dir=tmp_path / "artifacts",
        max_candidates=12,
        market_benchmark="SPY",
        market_max_symbols=80,
        market_request_pause_seconds=0,
        market_proxy_list=None,
        market_proxy_urls="",
        market_proxy_pool_url="",
        market_use_network=False,
        market_cache_dir=tmp_path / "market-cache",
        market_cache_max_age_days=14,
        recommendation_review=True,
        site_output_dir=tmp_path / "site",
        site_url="https://example.invalid/advisor",
        feed_title="Advisory Research",
    )

    assert result.report_json.exists()
    assert result.report_md.exists()
    assert result.report_manifest.exists()
    assert result.market_confirmation is not None
    assert result.market_confirmation.exists()
    assert result.recommendation_review_json is not None
    assert result.recommendation_review_json.exists()
    assert result.recommendation_review_md is not None
    assert result.recommendation_review_md.exists()
    assert "confirmation_quality" in result.market_confirmation.read_text(encoding="utf-8")
    assert (tmp_path / "site" / "index.html").exists()
    assert (tmp_path / "site" / result.report_json.name).exists()
    assert (tmp_path / "site" / result.recommendation_review_json.name).exists()

    report = json.loads(result.report_json.read_text(encoding="utf-8"))
    assert report["summary"]["top_recommended_symbols"]


def test_archive_backfill_discovers_dedupes_and_publishes_reports(tmp_path: Path) -> None:
    first = build_fixture_report(tmp_path / "artifacts-a", dt.date(2026, 5, 31))
    duplicate = build_fixture_report(tmp_path / "artifacts-b", dt.date(2026, 5, 31))
    second = build_fixture_report(tmp_path / "artifacts-c", dt.date(2026, 5, 24))

    reports = discover_report_paths([tmp_path], [duplicate])

    assert set(reports) == {first, duplicate, second}
    written = backfill_site_archive(
        report_paths=reports,
        output_dir=tmp_path / "site",
        site_url="https://example.invalid/advisor",
        feed_title="Advisory Research",
    )
    assert written
    assert (tmp_path / "site" / "archive.html").exists()
    assert (tmp_path / "site" / duplicate.name).exists()
    assert (tmp_path / "site" / second.name).exists()
    assert first.name == duplicate.name


def test_archive_backfill_collision_fails_before_existing_site_write(tmp_path: Path) -> None:
    first = build_fixture_report(tmp_path / "artifacts-a", dt.date(2026, 5, 31))
    second = build_fixture_report(tmp_path / "artifacts-b", dt.date(2026, 5, 31))
    first_payload = json.loads(first.read_text(encoding="utf-8"))
    second_payload = json.loads(second.read_text(encoding="utf-8"))
    second_payload["recommendations"][0]["reasons"] = ["different semantic content"]
    second.write_text(json.dumps(second_payload), encoding="utf-8")
    output = tmp_path / "site"
    output.mkdir()
    sentinel = output / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")

    with pytest.raises(ValueError, match="archive_destination_collision"):
        backfill_site_archive(
            report_paths=[first, second],
            output_dir=output,
            site_url="https://example.invalid/advisor",
            feed_title="Test",
        )
    assert list(output.iterdir()) == [sentinel]
    assert first_payload["as_of"] == second_payload["as_of"]


def test_backfill_current_report_requires_canonical_validated_basename(tmp_path: Path) -> None:
    current = build_fixture_report(tmp_path / "artifacts", dt.date(2026, 5, 31))
    noncanonical = tmp_path / "current.json"
    noncanonical.write_text(current.read_text(encoding="utf-8"), encoding="utf-8")
    output = tmp_path / "site"
    output.mkdir()
    sentinel = output / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")

    with pytest.raises(ValueError, match="mandatory_current_filename_invalid"):
        backfill_site_archive(
            report_paths=[noncanonical],
            current_report=noncanonical,
            output_dir=output,
            site_url="https://example.invalid/advisor",
            feed_title="Test",
        )
    assert list(output.iterdir()) == [sentinel]


def test_build_pipeline_collision_fails_before_site_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recovered = build_fixture_report(tmp_path / "recovered", dt.date(2026, 5, 31))
    recovered_payload = json.loads(recovered.read_text(encoding="utf-8"))
    recovered_payload["recommendations"][0]["reasons"] = ["different semantic content"]
    recovered.write_text(json.dumps(recovered_payload), encoding="utf-8")
    site = tmp_path / "site"
    site.mkdir()
    sentinel = site / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(build_pipeline_module, "recover_published_reports", lambda **_: [recovered])

    with pytest.raises(ValueError, match="archive_destination_collision"):
        build_advisory_artifacts(
            as_of=dt.date(2026, 5, 31),
            cadence="weekly",
            political_events_path=example_path("political_events.example.csv"),
            political_watchlist_path=example_path("political_watchlist.example.csv"),
            ai_signal_path=example_path("research_signal_context.example.json"),
            theme_momentum_path=example_path("theme_momentum_snapshot.example.json"),
            market_confirmation_path=None,
            output_dir=tmp_path / "artifacts",
            max_candidates=12,
            market_benchmark="SPY",
            market_max_symbols=80,
            market_request_pause_seconds=0,
            market_proxy_list=None,
            market_proxy_urls="",
            market_proxy_pool_url="",
            market_use_network=False,
            market_cache_dir=None,
            market_cache_max_age_days=14,
            site_output_dir=site,
            recover_site_archive=True,
        )
    assert list(site.iterdir()) == [sentinel]


def test_cross_repo_smoke_uses_fixture_artifacts_without_network(tmp_path: Path) -> None:
    summary = run_cross_repo_smoke(
        as_of="2026-05-31",
        political_events=example_path("political_events.example.csv"),
        political_watchlist=example_path("political_watchlist.example.csv"),
        ai_signal=example_path("research_signal_context.example.json"),
        theme_momentum=example_path("theme_momentum_snapshot.example.json"),
        work_dir=tmp_path / "smoke",
        site_url="https://example.invalid/advisor",
    )

    assert summary["recommendation_count"] >= 1
    assert (tmp_path / "smoke" / "site" / "index.html").exists()
