from __future__ import annotations

import re

from test_publisher import build_sample_report

from quant_advisor_research.publisher import (
    render_archive_html,
    render_feed_xml,
    render_index_html,
    render_report_html,
)

CJK = re.compile("[一-鿿]")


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
