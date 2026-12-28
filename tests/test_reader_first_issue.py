"""The research issue for a reader without finance training: age notice, input count, opening sentences."""

from __future__ import annotations

import datetime as dt
import html
import re
from copy import deepcopy

import pytest
from test_publisher import build_sample_report
from test_research_desk import _entry, _research_report

from quant_advisor_research.input_status import input_gap_counts
from quant_advisor_research.issue_validity import ISSUE_GRACE_DAYS, issue_state
from quant_advisor_research.plain_summary import plain_sentences
from quant_advisor_research.publisher import render_index_html, render_report_html

EXPIRES = dt.datetime(2026, 11, 7, 6, tzinfo=dt.UTC)
SECOND = dt.timedelta(seconds=1)
GRACE = dt.timedelta(days=ISSUE_GRACE_DAYS)
DUE_TEXT = "This is the latest issue (May 30, 2026). The next one is due on Sunday."
OVERDUE_TEXT = "This issue is old, and the next one is overdue."


def _issue() -> dict:
    report = _research_report()
    report["expires_at"] = "2026-11-07T06:00:00Z"
    return report


def _visible_notices(page: str) -> list[str]:
    found = re.findall(r'<div class="(notice[^"]*)" role="note"[^>]*data-when-\w+( hidden)?>(.*?)</div>', page)
    return [f"{css}: {re.sub('<[^>]+>', '', body)}" for css, hidden, body in found if not hidden]


@pytest.mark.parametrize(
    ("now", "state"),
    [
        (EXPIRES, "current"),
        (EXPIRES + SECOND, "due"),
        (EXPIRES + GRACE, "due"),
        (EXPIRES + GRACE + SECOND, "overdue"),
    ],
)
def test_latest_issue_is_calm_during_the_grace_and_warns_after_it(now: dt.datetime, state: str) -> None:
    report = _issue()
    assert issue_state(report, now) == state
    for page in (render_index_html([report], now=now), render_report_html(report, reports=[report], now=now)):
        notices = _visible_notices(page)
        assert "No current report" not in page
        if state == "current":
            assert notices == []
        elif state == "due":
            assert notices == [f"notice: {DUE_TEXT}"]
        else:
            assert len(notices) == 1 and notices[0].startswith(f"notice n-warn: {OVERDUE_TEXT}")


def test_script_applies_the_same_grace_as_the_published_page() -> None:
    script = render_index_html([_issue()]).split("<script>", 1)[1]
    assert f"exp + {ISSUE_GRACE_DAYS} * 86400000" in script
    assert 'show("due", expired && !overdue);' in script and 'show("overdue", overdue);' in script


def test_replaced_issue_is_called_expired_not_overdue() -> None:
    old, new = _issue(), _issue()
    new.update(as_of="2026-06-06", expires_at="2026-11-14T06:00:00Z")
    page = render_report_html(old, reports=[old, new], now=EXPIRES + SECOND)
    assert "This report has expired." in _visible_notices(page)[0]
    assert "overdue" not in page.split("<script>")[0]


def test_old_issue_without_an_expiry_never_replaces_the_newest_one() -> None:
    legacy, report = build_sample_report(), _issue()
    legacy["as_of"] = "2026-05-23"
    del legacy["expires_at"]
    page = render_index_html([legacy, report], now=EXPIRES + SECOND)
    assert _visible_notices(page) == [f"notice: {DUE_TEXT}"]


def _with_checks(*checks: tuple[str, str, str]) -> dict:
    report = _issue()
    report["input_checks"] = [
        {"name": name, "status": status, "detail": detail, "as_of": None} for name, status, detail in checks
    ]
    return report


def test_input_that_was_not_part_of_the_run_is_not_a_fault() -> None:
    report = _with_checks(
        ("political_events", "missing", "not_provided"),
        ("ai_signal", "missing", "not_provided"),
        ("market_confirmation", "available", "parsed"),
    )
    assert input_gap_counts(report) == (0, 1)
    index, copy = render_index_html([report]), render_report_html(report)
    for page in (index, copy):
        assert "missing or stale" not in page and ">Missing<" not in page
    assert "Political events" not in index
    assert "Not part of this run: Political events, AI research signal." in copy
    assert '<details class="panel evidence section" id="inputs">' in copy


@pytest.mark.parametrize(
    ("status", "detail"), [("stale", "expired"), ("invalid", "unreadable"), ("missing", "file_not_found")]
)
def test_supplied_input_with_a_problem_stays_visible(status: str, detail: str) -> None:
    report = _with_checks(
        ("political_events", "missing", "not_provided"),
        ("ai_signal", status, detail),
        ("market_confirmation", "available", "parsed"),
    )
    assert input_gap_counts(report) == (1, 2)
    index, copy = render_index_html([report]), render_report_html(report)
    for page in (index, copy):
        assert "One of two inputs is missing or stale." in page and "AI research signal" in page
    assert '<details class="panel evidence section" id="inputs" open>' in copy
    assert "part of the input data is missing or out of date" in plain_sentences(report)[2]


def _with_entries(*entries: dict, watchlist: tuple[str, ...] = ("XLE",)) -> dict:
    report = _issue()
    report["input_checks"] = []
    etf = report["research_sections"]["etf_section"]
    etf["entries"], etf["watchlist"] = list(entries), list(watchlist)
    return report


def _five(leader_second_rank: int | None) -> dict:
    return _with_entries(
        _entry("XLE", "Energy", 0.4, 1, leader_second_rank),
        _entry("XLV", "Health Care", 0.2, 2, 2),
        _entry("XLK", "Information Technology", 0.1, 3, 3),
        _entry("XLF", "Financials", 0.05, 4, 4),
        _entry("XLU", "Utilities", -0.1, None, 6),
        watchlist=("XLE", "XLV"),
    )


@pytest.mark.parametrize(
    ("second_rank", "ending"),
    [
        (1, ", and a second model, which removes the effect of the wider market, also ranks it first."),
        (4, ", and a second model, which removes the effect of the wider market, ranks it fourth of 5."),
        (5, ", but a second model, which removes the effect of the wider market, ranks it only fifth of 5: "
            "the two models disagree."),
        (None, "; there is no result from the second model to compare it with."),
    ],
)
def test_second_sentence_states_agreement_and_disagreement(second_rank: int | None, ending: str) -> None:
    found, means, does_not = plain_sentences(_five(second_rank))
    assert found.startswith(
        "Of the 5 sector funds (ETFs) compared, Energy and Health care gained the most over the past 12 months; "
    )
    assert means == f"This means Energy has led over the past year{ending}"
    assert does_not == (
        "It does not mean that these sectors or stocks will keep rising: the screens look only at the past, "
        "and nothing here is advice to buy or sell."
    )


def test_sentences_of_an_issue_without_picks() -> None:
    report = _with_entries(
        _entry("XLE", "Energy", -0.1, None, 1), _entry("XLU", "Utilities", -0.2, None, 2), watchlist=()
    )
    report["research_sections"]["stock_section"]["cards"] = []
    size = report["research_sections"]["stock_section"]["pool"]["size"]
    assert plain_sentences(report) == (
        "None of the 2 sector funds (ETFs) compared gained over the past 12 months; "
        f"none of the {size} stocks checked are on the reading list.",
        "This means no sector has a rising 12-month trend, so the screen names none.",
        "It does not mean that prices will fall from here: the screens look only at the past, "
        "and nothing here is advice to buy or sell.",
    )


def test_sentences_with_missing_prices_count_only_what_was_compared() -> None:
    report = _with_entries(
        _entry("XLE", "Energy", 0.1, 1, 1),
        _entry("XLU", "Utilities", -0.2, None, 2),
        _entry("XLK", "Information Technology", None, None, None),
    )
    del report["research_sections"]["stock_section"]
    found, _means, does_not = plain_sentences(report)
    assert found == (
        "Of the 2 sector funds (ETFs) compared (one more had too little price data), "
        "only Energy gained over the past 12 months."
    )
    assert "these sectors will keep rising" in does_not

    report = _with_entries(_entry("XLK", "Information Technology", None, None, None), watchlist=())
    found, means, does_not = plain_sentences(report)
    assert found.startswith("The sector funds (ETFs) could not be compared, because none had a full year of price data")
    assert means == "This means the issue says nothing about which sector leads."
    assert does_not.startswith("It does not mean that the sectors are weak:")


def _reader_text(page: str) -> str:
    """Visible text without folded details, styles and scripts."""
    page = re.sub(r"<(style|script|details)\b.*?</\1>", " ", page, flags=re.DOTALL)
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


def test_page_opens_with_the_sentences_and_uses_no_technical_terms() -> None:
    report = _issue()
    report["input_checks"] = []
    risk = {"text": "Market breadth is weak (soft defense).", "source_name": "x", "source_url": ""}
    section = report["research_sections"]["stock_section"]
    section["cards"][0]["risks"].append(risk)
    section["breadth_defense"] = {"state": "soft_defense", "breadth": 0.537}
    before = deepcopy(report)
    for page in (render_index_html([report]), render_report_html(report)):
        opening = page.split('<div class="standfirst">', 1)[1].split("</div>", 1)[0]
        assert re.findall(r"<p>(.*?)</p>", opening) == [html.escape(text) for text in plain_sentences(report)]
        text = _reader_text(page)
        terms = r"\b(gates?|horizons?|residual|shadow|soft defense)\b|z="
        assert not re.search(terms, text, re.IGNORECASE)
        assert "Market breadth is weak: 54% of the stocks screened trade above their 200-day average." in text
        # The recorded wording stays available, folded.
        assert "Price confirmation: 5/20/63-day returns" in page and "Price confirmation:" not in text
    assert report == before


def test_phone_shows_watch_for_without_opening_a_row() -> None:
    report = _issue()
    card = report["research_sections"]["stock_section"]["cards"][0]
    card["risks"] = [{"text": "Trading below the 200-day average.", "source_name": "x", "source_url": ""}]
    page = render_index_html([report])
    assert '<tr class="watch-line narrow"><td colspan="8">Watch for: ' in page
    assert "for the company name and the figures that do not fit here" in page
    wide = page.split("@media (max-width: 960px)", 1)[1].split("@media (max-width: 640px)", 1)[0]
    assert "tr.narrow { display: table-row; }" in wide and ".stocks .wide { display: none; }" in wide


def test_legacy_report_pages_use_the_same_plain_words() -> None:
    report = build_sample_report()
    report["final_decisions"]["recommendations"] = []
    for page in (render_index_html([report]), render_report_html(report)):
        assert not re.search(r"\b(gates?|horizons?)\b", _reader_text(page), re.IGNORECASE)
