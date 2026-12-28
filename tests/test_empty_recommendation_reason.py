from __future__ import annotations

import datetime as dt
from copy import deepcopy

from test_publisher import build_sample_report

from quant_advisor_research.advisory_report import build_final_decisions
from quant_advisor_research.contracts import validate_advisory_report
from quant_advisor_research.publisher import render_index_html, render_report_html
from quant_advisor_research.recommendation_reason import (
    empty_recommendation_facts,
    format_empty_recommendation_line,
)


def _empty_report() -> dict:
    report = build_sample_report()
    report["final_decisions"]["recommendations"] = []
    report["final_decisions"]["horizon_buckets"] = {"long": [], "medium": [], "short": []}
    report["final_decisions"]["horizon_rankings"] = {
        horizon: [{"symbol": "CANDIDATE", "action": "watch", "score": 0.1}]
        for horizon in ("long", "medium", "short")
    }
    report["final_decisions"]["horizon_summary"] = {
        "short": {"max_score": 0.39, "threshold": 0.60},
        "medium": {"max_score": 0.13, "threshold": 0.52},
        "long": {"max_score": 0.087, "threshold": 0.62},
    }
    # The display-layer base count is truncated; the final gate scored the
    # union of 10 base candidates plus 3 theme-only candidates.
    report["summary"]["base_recommendation_count"] = 8
    report["summary"]["candidate_universe_count"] = 10
    report["summary"]["final_recommendation_count"] = 0
    report["final_decisions"]["candidate_count"] = 13
    return report


def _degraded_input_checks() -> list[dict]:
    return [
        {"name": "political_events", "detail": "parsed", "status": "available", "as_of": "2026-11-27"},
        {"name": "political_watchlist", "detail": "parsed", "status": "available", "as_of": None},
        {"name": "ai_signal", "detail": "ai_signal_provenance_untrusted", "status": "invalid", "as_of": None},
        {
            "name": "theme_momentum",
            "detail": "theme_momentum_stale_as_of",
            "status": "stale",
            "as_of": "2026-10-02",
        },
        {"name": "market_confirmation", "detail": "parsed", "status": "available", "as_of": "2026-11-27"},
    ]


def _fresh_input_checks() -> list[dict]:
    return [
        {"name": "political_events", "detail": "parsed", "status": "available", "as_of": "2026-05-30"},
        {"name": "political_watchlist", "detail": "parsed", "status": "available", "as_of": None},
        {"name": "ai_signal", "detail": "fresh", "status": "available", "as_of": "2026-05-30"},
        {"name": "theme_momentum", "detail": "fresh", "status": "available", "as_of": "2026-05-30"},
        {"name": "market_confirmation", "detail": "parsed", "status": "available", "as_of": "2026-05-30"},
    ]


def _fresh_context() -> dict:
    return {
        name: {
            "present": True,
            "valid": True,
            "reason": "fresh",
            "as_of": "2026-05-30",
            "generated_at": "2026-05-30T00:00:00Z",
            "expires_at": "2026-06-06T00:00:00Z",
        }
        for name in ("ai_signal", "theme_momentum")
    }


def _complete_inputs(report: dict) -> dict:
    """Make a contract-valid report whose inputs are recorded as complete."""

    report["generated_at"] = "2026-05-31T12:00:00Z"
    report["expires_at"] = "2026-06-07T12:00:00Z"
    report["source_artifacts"]["ai_signal"] = "synthetic/ai_signal.json"
    report["source_artifacts"]["theme_momentum"] = "synthetic/theme_momentum.json"
    report["freshness"] = _fresh_context()
    report["input_checks"] = _fresh_input_checks()
    report["summary"]["data_quality_warnings"] = []
    validate_advisory_report(report)
    return report








def test_non_empty_picks_without_horizon_display_data_stay_non_empty() -> None:
    """Regression: empty detection must not depend on optional horizon fields."""

    report = build_sample_report()
    assert report["final_decisions"]["recommendations"]
    trimmed = deepcopy(report)
    for pick in trimmed["final_decisions"]["recommendations"]:
        pick.pop("primary_horizon", None)
        pick.pop("horizon_actions", None)
    validate_advisory_report(trimmed)

    report_page = render_report_html(trimmed)
    assert "Recommendations: none for this period" not in report_page
    assert "No horizon produced a qualifying recommendation" not in report_page

    homepage = render_index_html([trimmed], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    assert "Recommendations: none for this period" not in homepage
    assert "No horizon produced a qualifying recommendation" not in homepage


def test_candidate_count_uses_pretruncation_final_gate_set() -> None:
    """The final gate count includes theme-only and untruncated candidates."""

    report = _complete_inputs(_empty_report())
    line = format_empty_recommendation_line(report)
    assert "13 candidates screened; every score was below the minimum score" in line
    assert " 8 candidates" not in line
    assert "10 candidates" not in line

    base_candidates = [{"symbol": f"BASE{index}"} for index in range(3)]
    theme_momentum = {
        "theme_ranks": [
            {
                "theme_id": "theme-a",
                "theme_name": "Theme A",
                "rank": 1,
                "momentum_score": 0.05,
                "top_symbols": [{"symbol": "THEMEONLY", "momentum_score": 0.05}],
            }
        ]
    }
    decisions = build_final_decisions(base_candidates, theme_momentum)
    assert decisions["candidate_count"] == 4
    assert len(decisions["recommendations"]) == 0


def test_empty_without_complete_ranking_evidence_does_not_claim_all_below_gate() -> None:
    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_rankings"] = {}

    line = format_empty_recommendation_line(report)
    assert "every score was below the minimum score" not in line
    assert "ranking evidence is incomplete" in line
    assert "this result does not show that the scores were too low" in line
    assert "top score 0.390 / minimum 0.600" in line

    # The page's own caveat makes the same claim, so the two cannot disagree.
    page = render_report_html(report)
    assert "Ranking evidence is missing for one or more time frames" in page


def test_empty_with_a_score_above_its_gate_says_none_entered() -> None:
    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"] = {
        "short": {"max_score": 0.81, "threshold": 0.60},
        "medium": {"max_score": 0.13, "threshold": 0.52},
        "long": {"max_score": 0.087, "threshold": 0.62},
    }

    line = format_empty_recommendation_line(report)
    assert "13 candidates screened; none entered the recommendation list" in line
    assert "every score was below the minimum score" not in line
    assert "top score 0.810 / minimum 0.600" in line


def test_freshness_invalid_wins_over_available_input_check() -> None:
    report = _complete_inputs(_empty_report())
    # All input_checks still say available; freshness is the authoritative signal.
    report["freshness"]["theme_momentum"] = {
        "present": True,
        "valid": False,
        "reason": "stale_as_of",
    }

    line = format_empty_recommendation_line(report)
    assert "degraded inputs (theme momentum stale)" in line
    assert "every score was below the minimum score" not in line
    assert empty_recommendation_facts(report)["degraded_inputs"] == [
        {"name": "theme_momentum", "status": "stale"}
    ]




def test_score_precision_keeps_a_sub_gate_gap_visible() -> None:
    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"] = {
        "short": {"max_score": 0.599, "threshold": 0.600},
        "medium": {"max_score": 0.13, "threshold": 0.52},
        "long": {"max_score": 0.087, "threshold": 0.62},
    }

    line = format_empty_recommendation_line(report)
    assert "top score 0.599 / minimum 0.600" in line
    assert "0.60 / minimum 0.60 " not in line




def test_above_gate_reason_and_page_caveat_agree() -> None:
    """Regression: a high score must not be explained as below the gate."""

    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"]["short"] = {
        "max_score": 0.81,
        "threshold": 0.60,
    }
    validate_advisory_report(report)

    line = format_empty_recommendation_line(report)
    assert "13 candidates screened; none entered the recommendation list" in line
    assert "every score was below the minimum score" not in line

    report_page = render_report_html(report)
    homepage = render_index_html([report], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    for page in (report_page, homepage):
        assert format_empty_recommendation_line(report) in page
        assert "no score was high enough; this" not in page




