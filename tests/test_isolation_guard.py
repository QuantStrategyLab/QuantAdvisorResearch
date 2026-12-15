"""QuantAdvisorResearch is a reading-only desk: it must stay isolated from the trading stack."""

from __future__ import annotations

import ast
import datetime as dt
import json
from pathlib import Path

from quant_advisor_research.market_confirmation import PriceBar, write_cached_bars
from quant_advisor_research.build_pipeline import build_advisory_artifacts
from quant_advisor_research.stock_config import STOCK_TICKERS
from quant_advisor_research.sector_momentum import US_SECTOR_ETF_TICKERS

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_IMPORT_ROOTS = {"quant_platform_kit", "QuantPlatformKit", "broker", "ibkr", "ib_insync", "alpaca"}


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_sources_do_not_import_trading_or_execution_modules() -> None:
    for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]:
        assert not (_imported_roots(path) & FORBIDDEN_IMPORT_ROOTS), path


def test_runtime_dependencies_stay_empty() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "dependencies = []" in text


def _walk(value: object):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def test_run_never_allows_execution_and_writes_only_inside_its_outputs(tmp_path: Path) -> None:
    dates: list[dt.date] = []
    current = dt.date(2026, 5, 29)
    while len(dates) < 300:
        if current.weekday() < 5:
            dates.append(current)
        current -= dt.timedelta(days=1)
    dates.reverse()
    sandbox = tmp_path / "sandbox"
    cache = sandbox / "cache"
    for index, symbol in enumerate(("SPY", *US_SECTOR_ETF_TICKERS, *STOCK_TICKERS)):
        price, bars = 100.0, []
        for date in dates:
            bars.append(PriceBar(date=date, close=round(price, 6), volume=1.0))
            price *= 1.0 + 0.0004 + index * 0.00001
        write_cached_bars(symbol, bars, cache_dir=cache)
    before = {p for p in tmp_path.rglob("*")}
    result = build_advisory_artifacts(
        as_of=dt.date(2026, 5, 30),
        cadence="weekly",
        output_dir=sandbox / "out",
        market_use_network=False,
        market_cache_dir=cache,
        site_output_dir=sandbox / "site",
        site_url="https://example.invalid/advisor",
    )
    created = {p for p in tmp_path.rglob("*")} - before
    assert all(sandbox in p.parents for p in created), "wrote outside the configured outputs"

    report = json.loads(result.report_json.read_text(encoding="utf-8"))
    flags = [value for key, value in _walk(report) if key == "execution_allowed"]
    assert flags and all(flag is False for flag in flags)
    assert report["research_sections"]["execution_allowed"] is False
    assert report["policy"]["execution_allowed"] is False
    assert report["policy"]["account_specific_advice_allowed"] is False
    for path in (sandbox / "site").glob("top3_candidates*.json"):
        exported = json.loads(path.read_text(encoding="utf-8"))
        assert all(value is False for key, value in _walk(exported) if key == "execution_allowed")


def test_stock_module_only_reaches_allowlisted_public_hosts() -> None:
    from urllib.parse import urlparse

    from quant_advisor_research.stock_config import EDGAR_8K_URL, GOV_FEEDS, TICKER_NEWS_URL

    allowed = {"www.whitehouse.gov", "www.sec.gov", "www.federalreserve.gov", "www.nist.gov", "www.cisa.gov",
               "feeds.finance.yahoo.com"}
    urls = [feed.url for feed in GOV_FEEDS] + [EDGAR_8K_URL, TICKER_NEWS_URL]
    assert all(urlparse(url).scheme == "https" and urlparse(url).hostname in allowed for url in urls)
