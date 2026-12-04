"""Design invariants for the Quiet Institutional Finance site restyle.

These assert the emitted HTML/CSS, because the renderer concatenates stylesheet
fragments at publish time.
"""
from __future__ import annotations

import re

import pytest

from test_publisher import build_sample_report
from test_publisher_homepage_design import empty_report

from quant_advisor_research._html_renderer import (
    _PROVENANCE_WINDOW_DAYS,
    _provenance_state,
)
from quant_advisor_research.publisher import (
    index_inputs_verified,
    render_archive_html,
    render_report_html,
)


def _style(page: str) -> str:
    match = re.search(r"<style>(.*)</style>", page, re.DOTALL)
    assert match is not None
    return match.group(1)


def _provenance(page: str) -> str:
    return page.split('<div class="provenance"', 1)[1].split("</div></div>", 1)[0]


def test_provenance_strip_is_quiet_uses_recorded_sources_and_tips_the_check_time() -> None:
    report = build_sample_report()
    page = render_report_html(report)

    assert "40 天数据新鲜度" in page and "40-day data freshness" in page
    provenance = _provenance(page)
    assert provenance.count('class="prov-dot"') == 5
    # Only failed/stale sources get alarm colour; the sample records two failures.
    assert 'class="prov-item prov-failed is-failed" data-state="failed"' in provenance
    assert provenance.count('data-state="failed"') == 2
    assert provenance.count('data-state="stale"') >= 1
    assert 'data-aria-zh="数据新鲜度"' in provenance
    assert 'data-aria-en="Data freshness"' in provenance
    check_tip = page.split('class="tip prov-check"', 1)[1]
    assert "UTC" in check_tip
    # The custom tip replaces the native data-tip/title pair.
    assert "data-tip=" not in page and 'data-window=' not in page


def test_provenance_renders_unlabelled_sources_by_key() -> None:
    report = build_sample_report()
    report["freshness"]["custom_source"] = {
        "present": True,
        "valid": True,
        "reason": "fresh",
        "as_of": "2026-05-29",
    }
    provenance = _provenance(render_report_html(report))

    assert "custom_source" in provenance


def test_provenance_hides_itself_when_no_freshness_field_is_recorded() -> None:
    report = build_sample_report()
    report.pop("freshness", None)
    report.pop("input_checks", None)
    page = render_report_html(report)
    assert 'class="provenance"' not in page


def test_horizon_cards_show_a_meter_and_a_threshold_mark_on_tinted_fills() -> None:
    page = render_report_html(build_sample_report())
    conclusions = page.split('id="conclusions"', 1)[1]

    assert conclusions.count('class="col hz-card"') == 3
    assert conclusions.count('class="meter"') == 3
    assert "--meter-value: 59.2%" in conclusions
    assert "--meter-threshold: 52%" in conclusions
    assert conclusions.count('class="meter-threshold"') == 3
    assert 'class="hz-themes"' in conclusions
    assert "HBM / 存储" in conclusions
    assert 'data-aria-zh="置信度"' in conclusions
    assert 'data-aria-en="Confidence"' in conclusions

    style = _style(page)
    cards = re.search(r"\.col, \.hz-card \{([^}]*)\}", style)
    assert cards is not None and "border: 0" in cards.group(1)
    assert "--meter-track:" in style


def test_verified_empty_horizons_become_the_stay_in_cash_variant() -> None:
    page = render_report_html(empty_report())
    conclusions = page.split('id="conclusions"', 1)[1]

    assert conclusions.count("已核验 · 空仓观望") == 3
    assert conclusions.count("Verified: stay in cash") == 3
    assert "本期无推荐" not in conclusions
    assert "候选未达到推荐门槛" not in conclusions
    assert "不是交易建议" in conclusions
    # Verified inputs keep the evidence table collapsed.
    assert '<details class="panel evidence section" id="inputs">' in page


def test_unverified_inputs_with_below_gate_rankings_do_not_claim_verified() -> None:
    report = empty_report()
    assert all(
        candidate["action"] in {"watch", "skip"}
        for candidates in report["final_decisions"]["horizon_rankings"].values()
        for candidate in candidates
    )
    for check in report["input_checks"]:
        if check["name"] == "market_confirmation":
            check.update(status="missing", detail="not_provided", as_of=None)
    report["summary"]["data_quality_warnings"] = ["missing_market_confirmation"]
    assert not index_inputs_verified(report)

    page = render_report_html(report)
    conclusions = page.split('id="conclusions"', 1)[1]
    assert "已核验 · 空仓观望" not in conclusions
    assert "Verified: stay in cash" not in conclusions
    assert conclusions.count("本期无推荐") == 3
    # The conservative card points at the evidence, which is open.
    assert "原因见下方输入状态" in conclusions
    assert '<details class="panel evidence section" id="inputs" open>' in page


def test_evidence_table_is_collapsible_numeric_and_marks_stale_rows() -> None:
    report = build_sample_report()
    report["input_checks"] = [
        {"name": "political_events", "detail": "parsed", "status": "available", "as_of": "2026-05-29"},
        {"name": "theme_momentum", "detail": "expired", "status": "stale", "as_of": "2026-05-20"},
        {"name": "market_confirmation", "detail": "missing", "status": "missing", "as_of": None},
    ]
    page = render_report_html(report)

    assert '<details class="panel evidence section" id="inputs" open>' in page
    assert "<summary>" in page
    assert 'class="stack evidence-table"' in page
    assert 'class="num" data-h="数据日期"' in page
    assert 'class="row-stale"' in page
    assert 'class="row-excluded"' in page
    assert "b-warn" in page and "b-bad" in page


def test_unknown_and_unverified_rows_use_row_unknown_not_row_excluded() -> None:
    report = build_sample_report()
    report["input_checks"] = [
        {"name": "political_events", "detail": "unknown_state", "status": "unknown", "as_of": None},
        {"name": "market_confirmation", "detail": "unverified", "status": "unverified", "as_of": None},
    ]
    page = render_report_html(report)
    inputs = page.split('id="inputs"', 1)[1].split("</details>", 1)[0]

    assert inputs.count('class="row-unknown"') == 2
    assert 'class="row-excluded"' not in inputs


@pytest.mark.parametrize(
    ("label", "report", "expected"),
    [
        (
            "fresh_and_valid",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {
                        "present": True,
                        "valid": True,
                        "reason": "fresh",
                        "as_of": "2026-05-29",
                    }
                },
            },
            "ok",
        ),
        (
            "present_but_invalid",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {"present": True, "valid": False, "reason": "fresh"}
                },
            },
            "failed",
        ),
        (
            "unknown_reason",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {"present": True, "valid": True, "reason": "unexpected_reason"}
                },
            },
            "failed",
        ),
        (
            "older_than_window",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {
                        "present": True,
                        "valid": True,
                        "reason": "fresh",
                        "as_of": "2026-03-01",
                    }
                },
            },
            "stale",
        ),
        (
            "check_worse_than_freshness",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {
                        "present": True,
                        "valid": True,
                        "reason": "fresh",
                        "as_of": "2026-05-29",
                    }
                },
                "input_checks": [{"name": "ai_signal", "status": "missing", "as_of": None}],
            },
            "failed",
        ),
        (
            "freshness_worse_than_check",
            {
                "as_of": "2026-05-30",
                "freshness": {
                    "ai_signal": {
                        "present": True,
                        "valid": True,
                        "reason": "stale_as_of",
                        "as_of": "2026-05-29",
                    }
                },
                "input_checks": [{"name": "ai_signal", "status": "available", "as_of": "2026-05-29"}],
            },
            "stale",
        ),
    ],
)
def test_provenance_state_table(label: str, report: dict, expected: str) -> None:
    assert _provenance_state(report, "ai_signal") == expected, label


def test_provenance_window_label_uses_the_shared_constant() -> None:
    page = render_report_html(build_sample_report())
    assert f"{_PROVENANCE_WINDOW_DAYS}-day data freshness" in page
    assert f"{_PROVENANCE_WINDOW_DAYS} 天数据新鲜度" in page


def test_archive_sidebar_carries_the_rss_link_on_report_and_archive_pages() -> None:
    report = build_sample_report()
    for page in (render_report_html(report), render_archive_html([report])):
        assert 'class="panel archive-sidebar"' in page
        assert 'href="feed.xml"' in page


def test_method_and_gate_notes_live_in_hover_focus_tap_tips() -> None:
    page = render_report_html(build_sample_report())
    style = _style(page)

    assert '<p class="footnote">' not in page
    method = re.search(r'<span class="tip-body" id="tip-method" role="tooltip">(.*?)</span></span>', page)
    assert method is not None and "方法说明" in method.group(1)
    # The method link is next to the tip button, never inside the tooltip body.
    assert "href=" not in method.group(1)
    assert 'class="method-link" href="https://github.com/' in page
    assert 'class="method-line' in page and "不构成投资建议" in page
    assert ":hover .tip-body" in style and ":focus .tip-body" in style and ".tip[data-open] .tip-body" in style
    assert 'aria-describedby="tip-gate-note"' in page


def test_headings_take_their_weight_only_from_the_token() -> None:
    style = _style(render_report_html(build_sample_report()))
    for tag in ("h1", "h2", "h3"):
        rule = re.search(rf"{tag} \{{([^}}]*)\}}", style)
        assert rule is not None
        assert "var(--fw-heading)" in rule.group(1)
        assert "font-weight: 400" not in rule.group(1)
    assert "--fw-heading: 400" in style
    assert "font-weight: 600" not in style
    assert "font-weight: 650" not in style
    assert "prefers-reduced-motion" in style


def test_reviewed_unused_css_aliases_are_gone() -> None:
    style = _style(render_report_html(build_sample_report()))
    for selector in (
        ".horizon-card",
        ".confidence-meter",
        ".confidence-track",
        ".threshold-mark",
        ".empty-state",
        ".card-themes",
    ):
        assert selector not in style
    assert "details.evidence .panel-body" not in style


def test_mobile_layout_collapses_cards_archive_sidebar_and_tables() -> None:
    style = _style(render_report_html(build_sample_report()))
    phone = style.split("@media (max-width: 640px)", 1)[1].split("@media print", 1)[0]
    wide = style.split("@media (max-width: 960px)", 1)[1].split("@media (max-width: 640px)", 1)[0]

    assert ".cols { grid-template-columns: minmax(0, 1fr); }" in phone
    assert "table.stack thead" in phone
    assert ".archive-layout { grid-template-columns: minmax(0, 1fr); }" in wide
