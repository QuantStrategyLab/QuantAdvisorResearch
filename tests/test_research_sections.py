from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from quant_advisor_research import research_sections as rs
from quant_advisor_research.market_confirmation import PriceBar, write_cached_bars
from quant_advisor_research.research_render import render_research_html, render_research_markdown
from quant_advisor_research.sector_momentum import US_SECTOR_ETFS, evaluate_sector_momentum

AS_OF = dt.date(2026, 5, 29)


def _bars(count: int, daily: float, end: dt.date = AS_OF) -> list[PriceBar]:
    dates: list[dt.date] = []
    current = end
    while len(dates) < count:
        if current.weekday() < 5:
            dates.append(current)
        current -= dt.timedelta(days=1)
    dates.reverse()
    price = 100.0
    out = []
    for date in dates:
        out.append(PriceBar(date=date, close=price, volume=1.0))
        price *= 1.0 + daily
    return out


def test_etf_with_126_days_is_marked_insufficient_not_ranked() -> None:
    bars = {spec.ticker: _bars(300, 0.001) for spec in US_SECTOR_ETFS}
    bars["XLK"] = _bars(130, 0.01)  # strongest, but only about half a year of history
    result = evaluate_sector_momentum(bars, _bars(300, 0.0005), as_of=AS_OF)
    xlk = next(item for item in result["universe_rankings"] if item["ticker"] == "XLK")
    assert xlk["rank_status"] == "insufficient_history"
    assert xlk["tsmom_12m"] is None and xlk["tsmom_rank"] is None
    assert xlk["residual_momentum_rank"] is None
    assert "XLK" not in [item["ticker"] for item in result["top_candidates"]]
    assert result["insufficient_history_tickers"] == ["XLK"]


def test_stock_screen_ranks_full_history_only_and_stays_non_executable() -> None:
    bars = {t: _bars(300, 0.0005 + i * 0.00002) for i, t in enumerate(rs.STOCK_TICKERS)}
    bars["NVDA"] = _bars(100, 0.02)
    screen = rs.evaluate_stock_screen(bars, _bars(300, 0.0004), as_of=AS_OF)
    assert screen["execution_allowed"] is False
    assert screen["insufficient_history_tickers"] == ["NVDA"]
    assert "NVDA" not in screen["watchlist"]
    assert len(screen["watchlist"]) == rs.STOCK_WATCHLIST_SIZE
    assert screen["entries"][0]["rank"] == 1


def test_provenance_keeps_source_and_degradation(tmp_path: Path) -> None:
    write_cached_bars("XLE", _bars(300, 0.001), cache_dir=tmp_path)
    bars, record = rs.load_bars_with_provenance(
        "XLE", as_of=AS_OF, use_network=False, proxy_urls=[], cache_dir=tmp_path, cache_max_age_days=14
    )
    assert bars and record["source"] == "cache" and record["degraded"] is True
    assert record["warning"] == "network_disabled_cache_only"
    _, missing = rs.load_bars_with_provenance(
        "XLU", as_of=AS_OF, use_network=False, proxy_urls=[], cache_dir=tmp_path, cache_max_age_days=14
    )
    assert missing["source"] == "unavailable" and missing["bar_count"] == 0


def test_require_enough_data_fails_loudly() -> None:
    with pytest.raises(rs.InsufficientMarketDataError):
        rs.require_enough_data([{"bar_count": 0}] * 11, minimum=8, label="sector ETFs")


def _report() -> dict:
    etf_bars = {spec.ticker: _bars(300, 0.001) for spec in US_SECTOR_ETFS}
    spy = _bars(300, 0.0005)
    sector = evaluate_sector_momentum(etf_bars, spy, as_of=AS_OF)
    stock = rs.evaluate_stock_screen({t: _bars(300, 0.0006) for t in rs.STOCK_TICKERS}, spy, as_of=AS_OF)
    provenance = [
        {"symbol": "SPY", "source": "yahoo_chart", "warning": "", "bar_count": 300,
         "last_bar_date": "2026-05-29", "degraded": False},
        {"symbol": "XLE", "source": "yahoo_chart_cache", "warning": "price_cache_used", "bar_count": 300,
         "last_bar_date": "2026-05-27", "degraded": True},
    ]
    sections = rs.build_research_sections(
        as_of=AS_OF, generated_at="2026-05-31T12:30:00Z", sector_momentum=sector,
        stock_screen=stock, provenance=provenance,
    )
    return {"as_of": "2026-05-29", "research_sections": sections}


def test_sections_separate_times_and_render_neutral_wording() -> None:
    report = _report()
    sections = report["research_sections"]
    assert sections["data_as_of"] == "2026-05-29"
    assert sections["generated_at"] == "2026-05-31T12:30:00Z"
    assert sections["execution_allowed"] is False
    markdown = render_research_markdown(report, published_at="2026-05-31T13:00:00Z")
    html_page = render_research_html(report, published_at="2026-05-31T13:00:00Z")
    for text in (markdown, html_page):
        assert rs.DISCLAIMER in text
        assert "Published at: 2026-05-31T13:00:00Z" in text
        assert "Data as of: 2026-05-29" in text
        assert "price_cache_used" in text
        lowered = text.lower()
        assert "recommend" not in lowered and "top pick" not in lowered and "buy" not in lowered.split()
