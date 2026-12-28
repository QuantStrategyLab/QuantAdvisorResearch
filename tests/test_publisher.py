from __future__ import annotations

import datetime as dt

from copy import deepcopy
from pathlib import Path

from quant_advisor_research.advisory_report import build_advisory_report, write_json
from quant_advisor_research.publisher import (
    publish_reports,
    render_archive_html,
    render_feed_xml,
    render_index_html,
    render_report_html,
    render_reports_index_json,
    unique_report_paths_by_content,
)


ROOT = Path(__file__).resolve().parents[1]


def build_sample_report() -> dict:
    return build_advisory_report(
        as_of="2026-05-30",
        cadence="weekly",
        political_events_path=ROOT / "examples/political_events.example.csv",
        political_watchlist_path=ROOT / "examples/political_watchlist.example.csv",
        ai_signal_path=ROOT / "examples/research_signal_context.example.json",
        theme_momentum_path=ROOT / "examples/theme_momentum_snapshot.example.json",
    )


def test_render_report_html_is_direct_public_recommendation_page() -> None:
    html = render_report_html(build_sample_report())

    assert "--canvas: #ffffff" in html
    assert "--canvas: #131313" in html
    assert "report-grid" in html
    assert "panel" in html
    assert "primary-nav" in html
    assert "--sans" in html
    assert "--serif" in html
    assert "RSS feed" in html
    assert "Report date" in html
    assert 'rel="icon" type="image/svg+xml" href="favicon.svg"' in html
    assert 'class="nameplate"' in html
    assert "2–12 weeks" in html
    assert "ResearchSignalContextPipelines" not in html


def test_render_feed_xml_contains_report_item() -> None:
    feed = render_feed_xml([build_sample_report()], site_url="https://example.com/advisor", feed_title="Test Feed")

    assert "<rss version=\"2.0\">" in feed


def test_publish_reports_writes_site_files(tmp_path: Path) -> None:
    report = build_sample_report()
    report_path = tmp_path / "report.json"
    write_json(report_path, report)

    written = publish_reports([report_path], tmp_path / "site", site_url="https://example.com/advisor", feed_title="Test")

    filenames = {path.name for path in written}
    assert "index.html" in filenames
    assert "feed.xml" in filenames
    assert "favicon.svg" in filenames
    # The stylesheet's fonts and their licences ship with the pages.
    for name in ("libre-franklin", "source-serif-4"):
        assert f"{name}.woff2" in filenames and f"{name}-ofl.txt" in filenames
    assert "archive.html" in filenames
    assert "reports_index.json" in filenames
    assert "2026-05-30-weekly-model-recommendations.html" in filenames
    index_html = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    archive_html = (tmp_path / "site" / "archive.html").read_text(encoding="utf-8")
    favicon = (tmp_path / "site" / "favicon.svg").read_text(encoding="utf-8")
    assert "Read full report" in index_html
    assert 'rel="icon" type="image/svg+xml" href="favicon.svg"' in index_html
    assert 'class="nameplate"' in index_html
    assert "<svg" in favicon
    assert "#172033" in favicon
    assert "Read full report" in index_html
    assert "Archive" in index_html
    assert "Recent reports" in index_html
    assert "archive.html" in index_html
    assert "Archive" in archive_html
    assert "--sans" in index_html
    assert "--serif" in index_html
    assert 'id="latest"' in index_html
    assert 'class="stack"' in index_html
    assert "Read full report" in index_html


def make_report_for_date(base_report: dict, as_of: str) -> dict:
    report = deepcopy(base_report)
    report.update(schema_version="5", contract_version="model_recommendations.v5")
    for key in ("reference_time", "expires_at", "freshness", "input_digest"):
        report.pop(key)
    report["as_of"] = as_of
    report["generated_at"] = f"{as_of}T00:00:00+00:00"
    return report


def test_unique_report_paths_by_content_prefers_newer_logical_as_of(tmp_path: Path) -> None:
    base = build_sample_report()
    current = make_report_for_date(base, "2026-06-20")
    duplicate = make_report_for_date(base, "2026-06-21")
    older = make_report_for_date(base, "2026-06-13")

    current_path = tmp_path / "advisory_report_2026-06-20.json"
    duplicate_path = tmp_path / "advisory_report_2026-06-21.json"
    older_path = tmp_path / "advisory_report_2026-06-13.json"
    write_json(current_path, current)
    write_json(duplicate_path, duplicate)
    write_json(older_path, older)

    reports = unique_report_paths_by_content([current_path, duplicate_path, older_path])

    assert reports == [duplicate_path, older_path]


def test_index_limits_recent_history_and_archive_keeps_all_reports() -> None:
    base = build_sample_report()
    reports = [make_report_for_date(base, f"2026-05-{day:02d}") for day in range(1, 23)]

    index_html = render_index_html(reports)
    archive_html = render_archive_html(reports)
    feed = render_feed_xml(reports, site_url="https://example.com/advisor", feed_title="Test Feed")
    report_index = render_reports_index_json(reports)

    assert 'datetime="2026-05-22"' in index_html
    assert index_html.count('class="recent-report"') == 5
    assert 'datetime="2026-05-21"' in index_html
    assert 'datetime="2026-05-17"' in index_html
    assert 'datetime="2026-05-16"' not in index_html
    assert "archive.html" in index_html
    assert archive_html.count('class="archive-card"') == 22
    assert 'datetime="2026-05-01"' in archive_html
    assert feed.count("<item>") == 20
    assert '"reports"' in report_index
    assert '"as_of": "2026-05-22"' in report_index
    assert '"json": "advisory_report_2026-05-01.json"' in report_index


def test_render_report_html_treats_manifestless_operator_ai_as_no_op(tmp_path: Path) -> None:
    live_dir = tmp_path / "live"
    live_dir.mkdir()
    political_events = live_dir / "political_events.csv"
    political_watchlist = live_dir / "political_watchlist.csv"
    ai_signal = live_dir / "research_signal_context.json"
    theme_momentum = live_dir / "theme_momentum_snapshot.json"
    political_events.write_text((ROOT / "examples/political_events.example.csv").read_text(encoding="utf-8"), encoding="utf-8")
    political_watchlist.write_text((ROOT / "examples/political_watchlist.example.csv").read_text(encoding="utf-8"), encoding="utf-8")
    ai_signal.write_text((ROOT / "examples/research_signal_context.example.json").read_text(encoding="utf-8"), encoding="utf-8")
    theme_momentum.write_text((ROOT / "examples/theme_momentum_snapshot.example.json").read_text(encoding="utf-8"), encoding="utf-8")

    report = build_advisory_report(
        as_of="2026-05-30",
        cadence="weekly",
        political_events_path=political_events,
        political_watchlist_path=political_watchlist,
        ai_signal_path=ai_signal,
        theme_momentum_path=theme_momentum,
    )
    html = render_report_html(report)

    assert report["summary"]["source_mode"] == "operator_supplied"
    assert report["summary"]["data_quality_warnings"] == ["ai_signal_provenance_untrusted"]
    assert report["source_artifacts"]["ai_signal"] == ""
    assert "Input artifacts include example fixture paths" not in html


def test_render_report_html_groups_final_cards_by_horizon_and_rank() -> None:
    report = build_sample_report()

    def pick(symbol: str, horizon: str, score: float) -> dict:
        labels = {"long": "Long", "medium": "Medium", "short": "Short"}
        windows = {"long": "1-3 years", "medium": "2-12 weeks", "short": "1-10 trading days"}
        return {
            "symbol": symbol,
            "name": symbol,
            "primary_horizon": horizon,
            "primary_horizon_label": labels[horizon],
            "primary_horizon_window": windows[horizon],
            "combined_score": score,
            "source_score": 0.0,
            "momentum_score": score,
            "medium_context_score": score,
            "horizon_scores": {
                "long": {"score": score if horizon == "long" else 0.0},
                "medium": {"score": score if horizon == "medium" else 0.0},
                "short": {"score": score if horizon == "short" else 0.0},
            },
            "horizon_actions": {
                "long": "recommend" if horizon == "long" else "skip",
                "medium": "recommend" if horizon == "medium" else "skip",
                "short": "recommend" if horizon == "short" else "skip",
            },
            "business_summary": f"{symbol} background",
            "prospect_summary": f"{symbol} reason",
            "why_selected": ["ranked"],
            "risk_summary": "risk",
        }

    report["final_decisions"]["recommendations"] = [
        pick("MID2", "medium", 0.6),
        pick("SHORT1", "short", 0.7),
        pick("LONG1", "long", 0.8),
        pick("MID1", "medium", 0.9),
    ]

    html = render_report_html(report)

    assert 'class="cols"' in html
    assert 'id="h-long"' in html
    assert 'id="h-medium"' in html
    assert 'id="h-short"' in html
    assert html.index('id="h-long"') < html.index('id="h-medium"') < html.index('id="h-short"')
    assert html.index('id="p-medium-MID1"') < html.index('id="p-medium-MID2"')
    assert 'id="p-long-LONG1"' in html
    assert 'id="p-short-SHORT1"' in html




def test_short_and_medium_columns_use_primary_horizon_only() -> None:
    report = build_sample_report()
    report["final_decisions"]["recommendations"] = [
        {
            "symbol": "MU",
            "name": "Micron",
            "primary_horizon": "medium",
            "primary_horizon_label": "Medium",
            "primary_horizon_window": "2-12 weeks",
            "combined_score": 0.9,
            "source_score": 0.6,
            "momentum_score": 1.0,
            "medium_context_score": 0.9,
            "long_context_score": 0.6,
            "horizon_scores": {
                "short": {"score": 0.88},
                "medium": {"score": 0.9},
                "long": {"score": 0.7},
            },
            "horizon_actions": {"short": "recommend", "medium": "recommend", "long": "recommend"},
            "business_summary": "MU background",
            "prospect_summary": "MU reason",
            "why_selected": ["ranked"],
            "risk_summary": "risk",
        },
        {
            "symbol": "DELL",
            "name": "Dell",
            "primary_horizon": "short",
            "primary_horizon_label": "Short",
            "primary_horizon_window": "1-10 trading days",
            "combined_score": 0.8,
            "source_score": 0.6,
            "momentum_score": 0.7,
            "medium_context_score": 0.7,
            "long_context_score": 0.6,
            "horizon_scores": {
                "short": {"score": 0.8},
                "medium": {"score": 0.7},
                "long": {"score": 0.65},
            },
            "horizon_actions": {"short": "recommend", "medium": "recommend", "long": "recommend"},
            "business_summary": "DELL background",
            "prospect_summary": "DELL reason",
            "why_selected": ["ranked"],
            "risk_summary": "risk",
        },
    ]

    html = render_report_html(report)

    assert 'id="h-short"' in html
    short_start = html.index('id="h-short"')
    short_block = html[short_start:]
    assert 'id="p-short-DELL"' in short_block
    assert 'id="p-short-MU"' not in short_block

def test_render_report_html_renders_long_context_as_full_card_when_primary_bucket_is_medium() -> None:
    report = build_sample_report()
    report["final_decisions"]["recommendations"] = [
        {
            "symbol": "MU",
            "name": "Micron Technology",
            "primary_horizon": "medium",
            "primary_horizon_label": "Medium",
            "primary_horizon_window": "2-12 weeks",
            "combined_score": 0.9,
            "source_score": 0.1,
            "momentum_score": 0.9,
            "medium_context_score": 0.9,
            "long_context_score": 0.62,
            "horizon_scores": {
                "long": {"score": 0.66},
                "medium": {"score": 0.9},
                "short": {"score": 0.1},
            },
            "horizon_actions": {
                "long": "watch",
                "medium": "recommend",
                "short": "skip",
            },
            "business_summary": "MU background",
            "prospect_summary": "MU reason",
            "why_selected": ["ranked"],
            "risk_summary": "risk",
        }
    ]

    html = render_report_html(report)

    assert 'id="p-medium-MU"' in html
    assert 'id="p-long-MU"' in html
    assert "Long" in html
    assert "1–3 years" in html
    assert "MU background" in html
    assert "MU reason" in html


def test_render_report_html_includes_theme_momentum_context() -> None:
    report = build_advisory_report(
        as_of="2026-05-30",
        cadence="weekly",
        political_events_path=ROOT / "examples/political_events.example.csv",
        political_watchlist_path=ROOT / "examples/political_watchlist.example.csv",
        ai_signal_path=ROOT / "examples/research_signal_context.example.json",
        theme_momentum_path=ROOT / "examples/theme_momentum_snapshot.example.json",
    )
    report["summary"]["top_theme_ids"] = ["hbm_memory"]
    report["theme_momentum"] = {
        "available": True,
        "as_of": "2026-05-30",
        "taxonomy_version": "test-v1",
        "top_themes": [
            {
                "rank": 1,
                "theme_id": "hbm_memory",
                "theme_name": "HBM and memory",
                "sector": "technology",
                "momentum_score": 0.91,
                "breadth_3m": 1.0,
                "top_symbols": ["MU"],
            }
        ],
    }
    report["summary"]["theme_first_candidate_count"] = 1
    report["summary"]["top_theme_candidate_symbols"] = ["MU"]
    report["theme_first_candidates"] = [
        {
            "rank": 1,
            "symbol": "MU",
            "name": "Micron Technology",
            "primary_theme_id": "hbm_memory",
            "primary_theme_name": "HBM and memory",
            "symbol_momentum_score": 0.88,
            "return_3m": 0.28,
            "advisor_status": "Theme candidate",
            "source_confirmation": "No clear event catalyst",
            "industry_background": "Technology / HBM / memory",
            "recommendation_summary": "Technology / HBM / memory; stock momentum ranks high.",
            "risk_summary": "Review valuation, filings, drawdown and liquidity. No clear event catalyst.",
            "theme_ids": ["hbm_memory"],
            "themes": [{"theme_id": "hbm_memory", "theme_name": "HBM and memory"}],
            "reasons": ["Ranks high on theme momentum."],
        }
    ]

    html = render_report_html(report)

    assert "ResearchSignalContextPipelines" not in html
    assert '<section class="theme-momentum">' not in html
    assert "hbm_memory" not in html
    assert "MU" in html






def test_render_index_html_prefers_non_expired_report_as_latest() -> None:
    fresh = build_sample_report()
    fresh["as_of"] = "2026-05-20"
    fresh["expires_at"] = "2099-01-01T00:00:00Z"
    expired = build_sample_report()
    expired["as_of"] = "2026-05-30"
    expired["expires_at"] = "2020-01-01T00:00:00Z"

    html = render_index_html([expired, fresh], now=dt.datetime(2026, 6, 1, tzinfo=dt.UTC))
    latest_section = html.split('id="latest"', 1)[1].split('<aside', 1)[0]

    assert "2026-05-20" in latest_section
    assert "2026-05-30" not in latest_section
    assert "Read full report" in latest_section


def test_render_index_html_marks_overdue_when_only_expired_reports_remain() -> None:
    expired = build_sample_report()
    expired["as_of"] = "2026-05-30"
    expired["expires_at"] = "2020-01-01T00:00:00Z"

    html = render_index_html([expired], now=dt.datetime(2026, 6, 1, tzinfo=dt.UTC))
    latest_section = html.split('id="latest"', 1)[1]

    assert "Old, next issue overdue" in latest_section


