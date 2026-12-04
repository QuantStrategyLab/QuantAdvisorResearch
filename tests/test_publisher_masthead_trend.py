"""Issue masthead and 12-issue confidence sparkline on report pages.

The renderer concatenates its stylesheet and page fragments at publish time, so
these assert the emitted HTML rather than an intermediate template.
"""
from __future__ import annotations

import datetime as dt
import re

from test_publisher import build_sample_report

from quant_advisor_research.publisher import (
    render_index_html,
    render_report_html,
)


def make_report(as_of: str, scores: dict[str, float], *, threshold: float = 0.55) -> dict:
    report = build_sample_report()
    report["as_of"] = as_of
    report["final_decisions"]["horizon_summary"] = {
        horizon: {"max_score": score, "threshold": threshold}
        for horizon, score in scores.items()
    }
    return report


def weekly_reports() -> list[dict]:
    return [
        make_report("2026-11-14", {"long": 0.2, "medium": 0.4, "short": 0.3}),
        make_report("2026-11-21", {"long": 0.3, "medium": 0.5, "short": 0.4}),
        make_report("2026-11-28", {"long": 0.4, "medium": 0.6, "short": 0.5}),
    ]


def test_issue_number_is_the_cadence_position_by_report_date() -> None:
    reports = weekly_reports()
    daily = make_report("2026-11-20", {"long": 0.1, "medium": 0.1, "short": 0.1})
    daily["cadence"] = "daily"
    page = render_report_html(reports[-1], reports=[*reports, daily])

    assert "第 3 期 · 周度 · 2026 年 11 月 28 日" in page
    assert "Issue 3 · Weekly · Nov 28, 2026" in page
    # A different cadence never shifts the issue number.
    assert "第 4 期" not in page

    middle = render_report_html(reports[1], reports=reports)
    assert "第 2 期 · 周度 · 2026 年 11 月 21 日" in middle
    assert "Issue 2 · Weekly · Nov 21, 2026" in middle

    index = render_index_html(reports, now=dt.datetime(2026, 11, 29, tzinfo=dt.UTC))
    assert "第 3 期 · 周度 · 2026 年 11 月 28 日" in index
    assert "Issue 3 · Weekly · Nov 28, 2026" in index


def test_issue_masthead_falls_back_to_cadence_and_date_without_a_full_list() -> None:
    reports = weekly_reports()

    single = render_report_html(reports[-1])
    assert '<p class="issue-line">' in single
    assert "第 3 期" not in single
    assert "第 1 期" not in single
    assert "周度 · 2026 年 11 月 28 日" in single
    assert "Weekly · Nov 28, 2026" in single

    # A list that omits the rendered report cannot prove a position either.
    missing = render_report_html(reports[-1], reports=reports[:2])
    assert "第 3 期" not in missing
    assert "第 1 期" not in missing
    assert "周度 · 2026 年 11 月 28 日" in missing


def test_confidence_trend_renders_at_three_or_more_points() -> None:
    reports = weekly_reports()
    page = render_report_html(reports[-1], reports=reports)
    conclusions = page.split('id="conclusions"', 1)[1]

    assert conclusions.count('<figure class="sparkline"') == 3
    assert conclusions.count('class="sparkline-svg"') == 3
    assert 'aria-label="近 3 期最高分，门槛 0.55"' in conclusions
    assert "data-aria-en=\"Best score over the last 3 issues, gate 0.55\"" in conclusions
    assert "3 周前" in conclusions and "3 weeks ago" in conclusions
    assert "本期" in conclusions and "this issue" in conclusions
    medium_points = re.findall(r'<polyline class="sparkline-line" points="([^"]+)"', conclusions)[1]
    ys = [float(pair.split(",")[1]) for pair in medium_points.split()]
    assert len(ys) == 3 and ys[0] > ys[1] > ys[2]  # rising scores draw upward


def test_confidence_trend_hidden_below_three_points() -> None:
    reports = weekly_reports()

    two_points = render_report_html(reports[-1], reports=reports[-2:])
    assert '<figure class="sparkline"' not in two_points
    assert 'class="sparkline-svg"' not in two_points

    no_history = render_report_html(reports[-1])
    assert '<figure class="sparkline"' not in no_history
    assert 'class="sparkline-svg"' not in no_history


def test_confidence_trend_threshold_line_sits_at_the_gate() -> None:
    reports = weekly_reports()
    page = render_report_html(reports[-1], reports=reports)
    conclusions = page.split('id="conclusions"', 1)[1]

    match = re.search(
        r'<line class="sparkline-threshold" x1="0" y1="([\d.]+)" x2="120" y2="([\d.]+)"([^>]*)>',
        conclusions,
    )
    assert match is not None
    # The axis is scaled to the observed range: the medium scores (0.4, 0.5, 0.6)
    # straddle the 0.55 gate, so the gate line sits between their first and last points.
    medium_points = re.findall(r'<polyline class="sparkline-line" points="([^"]+)"', conclusions)[1]
    ys = [float(pair.split(",")[1]) for pair in medium_points.split()]
    medium_gate = re.findall(r'<line class="sparkline-threshold" x1="0" y1="([\d.]+)"', conclusions)[1]
    assert ys[-1] < float(medium_gate) < ys[0]
    assert match.group(1) == match.group(2)
    assert 'stroke-dasharray="3 3"' in match.group(3)
    assert 'stroke-width="2"' in match.group(3)
    assert 'data-threshold="0.55"' in conclusions
    assert "animation" not in conclusions
    assert "transition" not in conclusions
