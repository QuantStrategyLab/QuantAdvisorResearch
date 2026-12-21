from __future__ import annotations

import json
import re

from test_publisher import build_sample_report

from quant_advisor_research.advisory_report import english_window, infer_long_context_missing_reason, render_markdown
from quant_advisor_research.publisher import (
    render_archive_html,
    render_feed_xml,
    render_index_html,
    render_report_html,
)

CJK = re.compile(r"[\u4e00-\u9fff]")


def _pages() -> list[str]:
    report = build_sample_report()
    return [
        render_index_html([report]),
        render_report_html(report),
        render_archive_html([report]),
    ]


def test_html_root_is_english_without_locale_machinery() -> None:
    for page in _pages():
        assert '<html lang="en" data-theme="auto">' in page
        assert "data-locale" not in page
        assert "data-set-locale" not in page
        assert "data-title-zh" not in page
        assert 'data-l="zh"' not in page and 'data-l="en"' not in page
        assert "qar.locale" not in page


def test_page_chrome_and_rss_channel_have_no_chinese() -> None:
    for page in _pages():
        assert not CJK.search(re.sub(r"(?s)<article class=\"pick\".*?</article>", "", page).split("<main")[0])
        footer = page.split("<footer", 1)[1]
        assert not CJK.search(footer)
    feed = render_feed_xml([build_sample_report()], site_url="https://example.invalid", feed_title="Test")
    assert not CJK.search(feed)


def test_theme_toggle_is_a_labelled_button_and_hidden_without_js() -> None:
    page = render_index_html([build_sample_report()])
    assert '<button type="button" class="theme-toggle" hidden aria-label="Colour theme">' in page
    # One button cycles all three choices, so following the system stays reachable.
    assert 'var order = ["auto", "light", "dark"]' in page
    assert '"Colour theme: " + theme + ". Switch to " + next' in page


def test_no_mockup_url_overrides_in_production_script() -> None:
    page = render_index_html([build_sample_report()])
    assert "URLSearchParams" not in page
    assert "?now=" not in page
    assert "?lang=" not in page
    assert "?theme=" not in page
    assert "qar.theme" in page
    assert "Date.now()" in page


def test_generated_reports_and_markdown_have_no_chinese() -> None:
    report = build_sample_report()
    assert not CJK.search(json.dumps(report, ensure_ascii=False))
    assert not CJK.search(render_markdown(report))


def test_legacy_window_labels_from_upstream_become_english() -> None:
    # Producers may still send the earlier labels; escapes keep this file English.
    assert english_window("2-12\u5468") == "2-12 weeks"
    assert english_window("1-3\u5e74") == "1-3 years"
    assert english_window("1-10\u4e2a\u4ea4\u6613\u65e5") == "1-10 trading days"
    assert english_window("1-3 years") == "1-3 years"
    signal = {"horizon": "1-3\u5e74", "symbol_bias": {"MU": "watch"}}
    assert infer_long_context_missing_reason(signal) != "latest_signal_horizon_not_long"


def test_archived_chinese_text_is_kept_marked_and_explained() -> None:
    note = "Some passages in this report are in Chinese."
    report = build_sample_report()
    assert note not in render_report_html(report)

    original = "\u80fd\u6e90 <b>"
    report["final_decisions"]["recommendations"][0]["business_summary"] = original
    page = render_report_html(report)
    assert page.count(note) == 1
    assert '<dd><span lang="zh">\u80fd\u6e90 &lt;b&gt;</span></dd>' in page
