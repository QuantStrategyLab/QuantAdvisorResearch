from __future__ import annotations

from quant_advisor_research._html_renderer import (
    MAIN_SITE_URL,
    METHOD_DOC_URL,
    METHOD_DOC_URL_EN,
    render_index_html,
)
from quant_advisor_research.advisory_report import (
    AI_LONG_CONTEXT_SCORES,
    HORIZON_RECOMMEND_THRESHOLDS,
    build_final_decisions,
    horizon_action_for,
    render_markdown,
)
from quant_advisor_research.recommendation_reason import ranking_evidence_complete, threshold_unmet


def test_long_horizon_recommend_gate_is_reachable_for_positive_ai_context() -> None:
    assert (
        horizon_action_for(
            "long",
            score=HORIZON_RECOMMEND_THRESHOLDS["long"],
            source_score=0.40,
            momentum_score=0.20,
            medium_context_score=0.40,
            long_context_score=AI_LONG_CONTEXT_SCORES["positive"],
            market_score=0.50,
        )
        == "recommend"
    )
    assert (
        horizon_action_for(
            "long",
            score=HORIZON_RECOMMEND_THRESHOLDS["long"],
            source_score=0.40,
            momentum_score=0.20,
            medium_context_score=0.40,
            long_context_score=AI_LONG_CONTEXT_SCORES["watch"],
            market_score=0.50,
        )
        == "watch"
    )


def test_all_skip_candidates_still_populate_horizon_rankings() -> None:
    recommendations = [
        {
            "symbol": "SYNT",
            "name": "Synthetic Corp",
            "evidence_score": 0.0,
            "source_confidence": "no_event",
            "source_confidence_label": "无事件",
            "ai_context": {"bias": "neutral"},
        }
    ]
    decisions = build_final_decisions(recommendations, theme_momentum=None, market_confirmations=None)
    assert decisions["recommendations"] == []
    assert decisions["watchlist"] == []
    for horizon in ("short", "medium", "long"):
        assert len(decisions["horizon_rankings"][horizon]) == 1
        assert decisions["horizon_rankings"][horizon][0]["symbol"] == "SYNT"
        assert decisions["horizon_rankings"][horizon][0]["action"] == "skip"

    verified_report = {
        "as_of": "2026-11-28",
        "cadence": "weekly",
        "freshness": {
            "ai_signal": {"present": True, "valid": True, "reason": "fresh"},
            "theme_momentum": {"present": True, "valid": True, "reason": "fresh"},
        },
        "input_checks": [
            {"name": "political_events", "status": "available"},
            {"name": "political_watchlist", "status": "available"},
            {"name": "ai_signal", "status": "available"},
            {"name": "theme_momentum", "status": "available"},
            {"name": "market_confirmation", "status": "available"},
        ],
        "summary": {"data_quality_warnings": []},
        "final_decisions": decisions,
    }
    for horizon in ("short", "medium", "long"):
        assert threshold_unmet(verified_report, horizon) is True
    assert ranking_evidence_complete(verified_report) is True


def test_render_markdown_includes_empty_recommendation_explanation() -> None:
    report = {
        "as_of": "2026-11-28",
        "cadence": "weekly",
        "freshness": {
            "ai_signal": {"present": False, "valid": False, "reason": "not_provided"},
            "theme_momentum": {"present": True, "valid": False, "reason": "stale_as_of"},
        },
        "input_checks": [
            {"name": "ai_signal", "status": "invalid", "detail": "ai_signal_provenance_untrusted"},
            {"name": "theme_momentum", "status": "stale", "detail": "theme_momentum_stale_as_of"},
        ],
        "summary": {"data_quality_warnings": ["ai_signal_provenance_untrusted", "theme_momentum_stale_as_of"]},
        "final_decisions": {
            "recommendations": [],
            "horizon_buckets": {"short": [], "medium": [], "long": []},
            "horizon_rankings": {"short": [], "medium": [], "long": []},
            "candidate_count": 5,
        },
    }
    md = render_markdown(report)
    assert "暂无系统结论" in md
    assert "本期推荐：暂无" in md
    assert "输入降级" in md


def test_html_chrome_links_english_method_doc_and_main_site() -> None:
    report = {
        "as_of": "2026-11-28",
        "cadence": "weekly",
        "generated_at": "2026-11-29T12:00:00Z",
        "expires_at": "2026-12-06T12:00:00Z",
        "summary": {"top_theme_ids": [], "top_recommended_symbols": [], "data_quality_warnings": []},
        "final_decisions": {
            "recommendations": [],
            "horizon_buckets": {"short": [], "medium": [], "long": []},
            "horizon_rankings": {"short": [], "medium": [], "long": []},
        },
    }
    page = render_index_html([report])
    assert METHOD_DOC_URL in page
    assert METHOD_DOC_URL_EN in page
    assert f'href="{MAIN_SITE_URL}"' in page
