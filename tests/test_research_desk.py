"""The research issue page: fixed-rule wording, recorded figures only, and safe links."""

from __future__ import annotations

import re
from copy import deepcopy

import pytest
from test_publisher import build_sample_report
from test_research_sections import _report

from quant_advisor_research.publisher import render_index_html, render_report_html
from quant_advisor_research.research_desk import (
    card_metrics,
    desk_headline,
    desk_standfirst,
    format_minute,
    ordinal_word,
    render_sector_section,
    render_stock_section,
)
from quant_advisor_research.site_files import SITE_ASSET_DIR


def _entry(ticker: str, sector: str, value: float | None, rank: int | None, shadow: int | None) -> dict:
    return {
        "ticker": ticker, "sector": sector, "tsmom_12m": value, "tsmom_rank": rank,
        "residual_momentum_score": 0.1, "residual_momentum_rank": shadow,
        "rank_status": "ranked" if value is not None else "insufficient_history",
    }


def _sections(shadow: int | None = 5, rank: int | None = 1) -> dict:
    sections = deepcopy(_report()["research_sections"])
    sections["etf_section"]["entries"] = [
        _entry("XLU", "Utilities", -0.02, None, 1),
        _entry("XLE", "Energy", 0.3 if rank else -0.3, rank, shadow),
        _entry("XLK", "Information Technology", None, None, None),
    ]
    return sections


def _research_report() -> dict:
    report = build_sample_report()
    report["research_sections"] = deepcopy(_report()["research_sections"])
    return report


@pytest.mark.parametrize(
    ("shadow", "expected"),
    [
        (1, "Energy leads the sector screen on both models"),
        (2, "Energy leads the sector screen, and the second model ranks it second"),
        (5, "Energy leads the sector screen, but the second model ranks it fifth"),
        (None, "Energy leads the sector screen"),
    ],
)
def test_headline_states_the_leader_and_the_second_model(shadow: int | None, expected: str) -> None:
    assert desk_headline(_sections(shadow)) == expected


def test_headline_never_names_a_leader_without_a_positive_trend() -> None:
    assert desk_headline(_sections(rank=None)) == "No sector ETF has a positive full-year trend"


def test_standfirst_counts_missing_filings_and_omits_unrecorded_facts() -> None:
    sections = _sections()
    cards = sections["stock_section"]["cards"]
    assert "none of them has a filing" in desk_standfirst(sections)

    cards[0]["risks"] = [risk for risk in cards[0]["risks"] if "No filing" not in risk["text"]]
    assert "one of them lacks a filing" in desk_standfirst(sections)

    sections["etf_section"]["market_regime"] = {}
    sections["stock_section"]["breadth_defense"] = {"state": "unknown", "breadth": None}
    sections["stock_section"]["cards"] = []
    assert desk_standfirst(sections) == "No stock passed the checks for the watchlist this period."


def test_unranked_sectors_show_no_rank_and_no_bar() -> None:
    etf = _sections()["etf_section"]
    page = render_sector_section(etf)
    first = page.split('<div class="first">', 1)[1].split('<div class="lines">', 1)[0]
    assert "<i>1</i><b>XLE</b>" in first
    assert first.count("<i>–</i>") == 2
    assert first.count("<u") == 2 and "n/a" in first
    # Two sectors have a rank in both orders; the unranked one draws no line.
    assert page.count("<path") == 2


def test_stock_figures_come_from_recorded_text_or_are_not_available() -> None:
    card = {
        "reasons": [
            {"factor": "events", "text": "News headline: versus SPY +99.9% (20d), +99.9% (63d)"},
            {"factor": "quant_base", "text": "x: 12-1 momentum -8.5%, 6-1 momentum +1.0%, gap to 200-day average n/a, 63-day volatility 56%."},
            {"factor": "market_confirmation", "text": "Price confirmation: versus SPY +3.0% (20d), -1.2% (63d)."},
        ]
    }
    assert card_metrics(card) == {
        "vs_spy_20d": "+3.0%", "vs_spy_63d": "-1.2%", "momentum": "-8.5%", "gap": "n/a", "volatility": "56%",
    }
    assert set(card_metrics({"reasons": []}).values()) == {"n/a"}


def test_builder_wording_stays_readable_by_the_table() -> None:
    fields = {"quant_base": ("momentum", "gap", "volatility"), "market_confirmation": ("vs_spy_20d", "vs_spy_63d")}
    seen = set()
    for card in _report()["research_sections"]["stock_section"]["cards"]:
        metrics = card_metrics(card)
        for factor in {reason["factor"] for reason in card["reasons"]} & set(fields):
            seen.add(factor)
            assert all(metrics[name] != "n/a" for name in fields[factor]), (card["ticker"], factor)
    assert "market_confirmation" in seen


def test_stock_text_is_escaped_and_only_https_sources_are_linked() -> None:
    section = _sections()["stock_section"]
    card = section["cards"][0]
    card["name"] = "<b>Name</b>"
    card["reasons"].insert(0, {
        "factor": "events", "text": "News headline: <script>x</script>", "source_name": "Feed",
        "source_url": "javascript:alert(1)", "first_seen_at": "2026-05-31T12:00:00Z",
    })
    page = render_stock_section(section)
    assert "<script>" not in page and "<b>Name</b>" not in page
    assert "javascript:" not in page
    assert "&lt;script&gt;x&lt;/script&gt;" in page


def test_stock_cases_are_readable_without_scripting() -> None:
    page = render_stock_section(_sections()["stock_section"])
    controls = re.findall(r'aria-controls="([^"]+)"', page)
    assert controls and all(f'<tr class="case" id="{name}">' in page for name in controls)
    # Only the script folds a case and announces its state.
    assert "aria-expanded" not in page


def test_empty_watchlist_has_no_table() -> None:
    section = {**_sections()["stock_section"], "cards": []}
    page = render_stock_section(section)
    assert "No stock passed the checks for the watchlist this period." in page and "<table" not in page


def test_research_issue_pages_have_one_h1_unique_ids_and_live_anchors() -> None:
    report = _research_report()
    for page in (render_index_html([report]), render_report_html(report, reports=[report])):
        assert page.count("<h1") == 1
        ids = re.findall(r'\bid="([^"]+)"', page)
        assert len(ids) == len(set(ids))
        assert set(re.findall(r'href="#([^"]+)"', page)) <= set(ids)
        assert "Conclusions by time frame" in page
        assert "Valid until" in page


def test_research_index_warns_about_an_overdue_issue() -> None:
    report = _research_report()
    report["expires_at"] = "2020-01-01T00:00:00Z"
    page = render_index_html([report])
    assert '<div class="notice n-warn" role="note" data-when-overdue>' in page
    assert "This issue is old, and the next one is overdue." in page


def test_every_issue_page_carries_one_expiry_marker_for_the_script() -> None:
    # Without the marker the script never reveals the expired notice on a page already open or published.
    for report in (_research_report(), build_sample_report()):
        report["expires_at"] = "2026-11-07T06:00:00Z"
        for page in (render_index_html([report]), render_report_html(report)):
            assert page.count('<span data-expires="2026-11-07T06:00:00Z"></span>') == 1
            body = page.split("<script>")[0]
            assert "data-when-overdue" in body or "data-when-expired" in body


def test_unknown_input_names_are_not_echoed_in_the_data_notes() -> None:
    report = _research_report()
    report["input_checks"] = [{"name": "private-input", "detail": "x", "status": "missing", "as_of": None}]
    page = render_index_html([report])
    assert "private-input" not in page
    assert "One of one inputs is missing or stale." in page


def test_pages_load_nothing_from_other_hosts() -> None:
    page = render_index_html([_research_report()])
    fonts = re.findall(r'url\("([^"]+)"\)', page)
    assert fonts and all((SITE_ASSET_DIR / name).is_file() for name in fonts)
    assert not re.search(r'(?:src|srcset)="https?:', page)


def test_date_and_ordinal_wording() -> None:
    assert format_minute("2026-12-27T17:39:37Z") == "Dec 27, 2026, 17:39 UTC"
    assert format_minute("not a date") == "not a date"
    assert [ordinal_word(n) for n in (1, 12, 13, 21, 22, 111)] == ["first", "twelfth", "13th", "21st", "22nd", "111th"]
