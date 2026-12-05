from __future__ import annotations

import datetime as dt
from pathlib import Path
import re

import pytest

from quant_advisor_research.build_pipeline import build_advisory_artifacts, build_arg_parser


ROOT = Path(__file__).resolve().parents[1]
RSCP_MARKERS = (
    "QuantStrategyLab/ResearchSignalContextPipelines",
    "research-signal-context",
    "--signal-repo",
)


def workflow_text(name: str) -> str:
    return (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("workflow", "expected_cron"),
    [
        ("weekly_advisory_review.yml", "30 12 * * 0"),
        ("publish_advisory_site.yml", "0 13 * * 0"),
    ],
)
def test_weekly_workflows_run_after_saturday_closes_without_changing_utc_time(
    workflow: str, expected_cron: str
) -> None:
    text = workflow_text(workflow)
    assert re.findall(r'^\s+- cron: "([^"]+)"$', text, flags=re.MULTILINE) == [expected_cron]
    assert "default_weekly_as_of" in text


def test_public_workflows_default_to_live_event_inputs() -> None:
    for workflow in ("weekly_advisory_review.yml", "publish_advisory_site.yml", "monthly_advisory_review.yml"):
        text = workflow_text(workflow)
        assert "data/live/political_events.csv" in text
        assert "data/live/political_watchlist.csv" in text
        assert "examples/political_events.example.csv" not in text
        assert "examples/political_watchlist.example.csv" not in text
        assert "market_confirmation_path" in text
        assert "scripts/build_advisory_artifacts.py" in text
        assert "scripts/build_market_confirmation.py" not in text
        assert "market_data_proxy_urls" in text
        assert "MARKET_DATA_PROXY_POOL_URL" in text
        assert "actions/cache/restore@caa296126883cff596d87d8935842f9db880ef25" in text
        assert "actions/cache/save@caa296126883cff596d87d8935842f9db880ef25" in text
        assert "--market-cache-dir .cache/market-data" in text
        assert "--recommendation-review" in text
        for marker in RSCP_MARKERS + ("--ai-signal", "--theme-momentum"):
            assert marker not in text

    weekly = workflow_text("weekly_advisory_review.yml")
    assert "ADVISORY_REPORT_PATH=data/output/weekly_advisory_review/advisory_report_${AS_OF}.json" in weekly
    assert "M0_RESEARCH_SOURCE_SNAPSHOT_PATH=data/output/weekly_advisory_review/m0_research_source_snapshot_${AS_OF}.json" in weekly
    assert "python -m quant_advisor_research.m0_research_source_snapshot" in weekly
    assert "--report \"${ADVISORY_REPORT_PATH}\"" in weekly
    assert "--output-json \"${M0_RESEARCH_SOURCE_SNAPSHOT_PATH}\"" in weekly


def test_cross_repo_smoke_workflow_uses_local_context_fixtures() -> None:
    text = workflow_text("cross_repo_smoke.yml")

    assert "QuantStrategyLab/PoliticalEventTrackingResearch" in text
    assert "data/live/political_events.csv" in text
    assert "data/live/political_watchlist.csv" in text
    assert "examples/research_signal_context.example.json" in text
    assert "examples/theme_momentum_snapshot.example.json" in text
    assert "scripts/run_cross_repo_smoke.py" in text
    for marker in RSCP_MARKERS:
        assert marker not in text


def test_build_cli_accepts_omitted_research_context_inputs(tmp_path: Path) -> None:
    args = build_arg_parser().parse_args(
        [
            "--as-of",
            "2026-05-31",
            "--cadence",
            "weekly",
            "--political-events",
            str(ROOT / "examples" / "political_events.example.csv"),
            "--political-watchlist",
            str(ROOT / "examples" / "political_watchlist.example.csv"),
            "--output-dir",
            str(tmp_path / "output"),
        ]
    )

    assert args.ai_signal is None
    assert args.theme_momentum is None


def test_build_pipeline_runs_without_research_context_inputs(tmp_path: Path) -> None:
    result = build_advisory_artifacts(
        as_of=dt.date(2026, 5, 31),
        cadence="weekly",
        political_events_path=ROOT / "examples" / "political_events.example.csv",
        political_watchlist_path=ROOT / "examples" / "political_watchlist.example.csv",
        ai_signal_path=None,
        theme_momentum_path=None,
        market_confirmation_path=None,
        output_dir=tmp_path / "output",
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

    assert result.report_json.is_file()
    assert result.market_confirmation is not None


def test_workflow_default_as_of_uses_only_closed_period_helpers() -> None:
    expected_helpers = {
        "weekly_advisory_review.yml": "default_weekly_as_of",
        "publish_advisory_site.yml": "default_weekly_as_of",
        "monthly_advisory_review.yml": "default_monthly_as_of",
        "cross_repo_smoke.yml": "default_daily_as_of",
    }
    for workflow, helper in expected_helpers.items():
        text = workflow_text(workflow)
        assert helper in text
        assert "date -u +%F" not in text
