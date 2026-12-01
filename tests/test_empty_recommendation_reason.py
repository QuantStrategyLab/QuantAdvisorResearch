from __future__ import annotations

import datetime as dt
from copy import deepcopy

from test_publisher import build_sample_report

from quant_advisor_research.advisory_report import build_final_decisions
from quant_advisor_research.contracts import validate_advisory_report
from quant_advisor_research.notifications import format_telegram_message
from quant_advisor_research.publisher import render_index_html, render_report_html
from quant_advisor_research.recommendation_reason import (
    empty_recommendation_facts,
    format_empty_recommendation_line,
    format_empty_recommendation_reason,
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


def test_empty_with_degraded_inputs_never_claims_below_gate() -> None:
    report = _empty_report()
    report["summary"]["data_quality_warnings"] = [
        "ai_signal_provenance_untrusted",
        "theme_momentum_stale_as_of",
    ]
    report["input_checks"] = _degraded_input_checks()

    expected_reason = (
        "输入降级（AI 信号无效、主题动量过期）；13 个候选已评分，"
        "本期结果不作“未达门槛”解读（最高 0.390 / 门槛 0.600）"
    )
    line = format_empty_recommendation_line(report)
    assert line == f"本期推荐：暂无 — {expected_reason}"
    assert "均未过门槛" not in line
    assert format_empty_recommendation_reason(report) == expected_reason

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    assert line in message
    assert "输入降级：AI 信号无效、主题动量过期" not in message
    assert "均未过门槛" not in message

    report_page = render_report_html(report)
    assert report_page.count(line) == 1

    homepage = render_index_html(
        [report],
        now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC),
    )
    assert line in homepage

    facts = empty_recommendation_facts(report)
    assert facts["candidate_count"] == 13
    assert facts["top_score"] == 0.39
    assert facts["top_threshold"] == 0.60
    assert facts["degraded_inputs"] == [
        {"name": "ai_signal", "status": "invalid"},
        {"name": "theme_momentum", "status": "stale"},
    ]
    assert facts["inputs_verified"] is False
    assert facts["ranking_evidence_complete"] is False


def test_empty_clean_claims_below_gate_and_fixture_is_contract_valid() -> None:
    report = _complete_inputs(_empty_report())

    expected = "本期推荐：暂无 — 13 个候选均未过门槛（最高 0.390 / 门槛 0.600）"
    assert format_empty_recommendation_line(report) == expected
    assert "输入降级" not in expected

    # The "complete inputs" fixture is publishable, not just plausible.
    validate_advisory_report(report)

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    assert expected in message
    assert "输入降级" not in message

    report_page = render_report_html(report)
    assert expected in report_page
    assert "输入降级" not in report_page

    homepage = render_index_html([report], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    assert expected in homepage


def test_non_empty_recommendations_keep_existing_output() -> None:
    report = build_sample_report()
    assert report["final_decisions"]["recommendations"]

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    assert "本期推荐：" in message
    assert "本期推荐：暂无" not in message
    assert "输入降级" not in message

    report_page = render_report_html(report)
    assert "本期推荐：暂无" not in report_page
    assert "输入降级" not in report_page

    homepage = render_index_html([report], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    assert "本期推荐：暂无" not in homepage
    assert "输入降级" not in homepage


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
    assert "本期推荐：暂无" not in report_page
    assert "本期三个周期均未产生合格推荐" not in report_page

    homepage = render_index_html([trimmed], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    assert "本期推荐：暂无" not in homepage
    assert "本期三个周期均未产生合格推荐" not in homepage


def test_candidate_count_uses_pretruncation_final_gate_set() -> None:
    """The final gate count includes theme-only and untruncated candidates."""

    report = _complete_inputs(_empty_report())
    line = format_empty_recommendation_line(report)
    assert "13 个候选均未过门槛" in line
    assert "8 个候选" not in line
    assert "10 个候选" not in line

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
    assert "均未过门槛" not in line
    assert "排名证据不足" in line
    assert "本期结果不作“未达门槛”解读" in line
    assert "最高 0.390 / 门槛 0.600" in line

    # The page's own caveat makes the same claim, so the two cannot disagree.
    page = render_report_html(report)
    assert "部分周期缺少排名证据" in page


def test_empty_with_a_score_above_its_gate_says_none_entered() -> None:
    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"] = {
        "short": {"max_score": 0.81, "threshold": 0.60},
        "medium": {"max_score": 0.13, "threshold": 0.52},
        "long": {"max_score": 0.087, "threshold": 0.62},
    }

    line = format_empty_recommendation_line(report)
    assert "13 个候选均未进入推荐" in line
    assert "均未过门槛" not in line
    assert "最高 0.810 / 门槛 0.600" in line


def test_freshness_invalid_wins_over_available_input_check() -> None:
    report = _complete_inputs(_empty_report())
    # All input_checks still say available; freshness is the authoritative signal.
    report["freshness"]["theme_momentum"] = {
        "present": True,
        "valid": False,
        "reason": "stale_as_of",
    }

    line = format_empty_recommendation_line(report)
    assert "输入降级（主题动量过期）" in line
    assert "均未过门槛" not in line
    assert empty_recommendation_facts(report)["degraded_inputs"] == [
        {"name": "theme_momentum", "status": "stale"}
    ]


def test_unknown_input_names_are_never_published_in_the_reason_line() -> None:
    report = _empty_report()
    report["summary"]["data_quality_warnings"] = ["unknown_input_invalid"]
    report["input_checks"] = _degraded_input_checks() + [
        {"name": "SYNTHETIC_PRIVATE_LABEL", "detail": "private", "status": "invalid", "as_of": None}
    ]

    line = format_empty_recommendation_line(report)
    assert "SYNTHETIC_PRIVATE_LABEL" not in line
    assert "其他输入（1 项）" in line
    facts = empty_recommendation_facts(report)
    assert facts["other_degraded_input_count"] == 1
    assert all(item["name"] != "SYNTHETIC_PRIVATE_LABEL" for item in facts["degraded_inputs"])

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    page = render_report_html(report)
    for published in (message, page):
        assert "SYNTHETIC_PRIVATE_LABEL" not in published
        assert "其他输入（1 项）" in published


def test_score_precision_keeps_a_sub_gate_gap_visible() -> None:
    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"] = {
        "short": {"max_score": 0.599, "threshold": 0.600},
        "medium": {"max_score": 0.13, "threshold": 0.52},
        "long": {"max_score": 0.087, "threshold": 0.62},
    }

    line = format_empty_recommendation_line(report)
    assert "最高 0.599 / 门槛 0.600" in line
    assert "0.60 / 门槛 0.60" not in line


def test_empty_notification_reason_is_also_bilingual() -> None:
    report = _complete_inputs(_empty_report())

    message = format_telegram_message(report, site_url="https://example.com/advisor", lang="en")
    assert (
        "Recommendations: none for this period — 13 candidates screened; "
        "all remained below the gate (top 0.390 / gate 0.600)"
    ) in message


def test_above_gate_reason_and_page_caveat_agree() -> None:
    """Regression: a high score must not be explained as below the gate."""

    report = _complete_inputs(_empty_report())
    report["final_decisions"]["horizon_summary"]["short"] = {
        "max_score": 0.81,
        "threshold": 0.60,
    }
    validate_advisory_report(report)

    line = format_empty_recommendation_line(report)
    assert "13 个候选均未进入推荐" in line
    assert "均未过门槛" not in line

    report_page = render_report_html(report)
    homepage = render_index_html([report], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    for page in (report_page, homepage):
        assert line in page
        assert "信号未达到门槛" not in page
        assert "signals did not meet the gate" not in page
        assert "信号未进入推荐" in page


def test_old_report_without_candidate_counts_omits_the_count() -> None:
    """Regression: never publish the truncated base list length as the count."""

    report = _complete_inputs(_empty_report())
    del report["final_decisions"]["candidate_count"]
    del report["summary"]["candidate_universe_count"]
    validate_advisory_report(report)

    line = format_empty_recommendation_line(report)
    assert "候选数未记录" in line
    for base_count in ("8", "10", "13"):
        assert f"{base_count} 个候选" not in line
    assert "个候选已评分" not in line

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    assert line in message
    for base_count in ("8", "10", "13"):
        assert f"{base_count} 个候选" not in message

    facts = empty_recommendation_facts(report)
    assert facts["candidate_count"] is None


def test_missing_final_decisions_renders_no_derived_explanation() -> None:
    """Regression: an unrecorded final list is not an explicit empty result."""

    report = build_sample_report()
    report.pop("final_decisions")
    validate_advisory_report(report)

    assert format_empty_recommendation_reason(report) == ""
    assert format_empty_recommendation_line(report) == "本期推荐：暂无"
    assert (
        format_empty_recommendation_line(report, lang="en")
        == "Recommendations: none for this period"
    )

    message = format_telegram_message(report, site_url="https://example.com/advisor")
    report_page = render_report_html(report)
    homepage = render_index_html([report], now=dt.datetime(2026, 5, 31, tzinfo=dt.UTC))
    for published in (message, report_page, homepage):
        assert "个候选已评分" not in published
        assert "候选数未记录" not in published
        assert "candidates scored" not in published
        assert "candidate count not recorded" not in published
    assert "本期推荐：暂无 —" not in report_page
    assert "本期推荐：暂无 —" not in homepage
