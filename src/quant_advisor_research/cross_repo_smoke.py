from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import tempfile
from pathlib import Path
from typing import Any

from .build_pipeline import DEFAULT_FEED_TITLE, DEFAULT_SITE_URL, build_advisory_artifacts, parse_date
from .market_confirmation import PriceBar, write_cached_bars
from .sector_momentum import US_SECTOR_ETF_TICKERS
from .stock_section import choose_pool


REQUIRED_HORIZONS = ("long", "medium", "short")
SMOKE_BAR_COUNT = 270


def _smoke_weekdays(as_of: dt.date, count: int = SMOKE_BAR_COUNT) -> list[dt.date]:
    days: list[dt.date] = []
    cursor = as_of
    while len(days) < count:
        if cursor.weekday() < 5:
            days.append(cursor)
        cursor -= dt.timedelta(days=1)
    days.reverse()
    return days


def _populate_smoke_market_cache(cache_dir: Path, as_of: dt.date) -> None:
    """Seed deterministic offline price bars so standalone smoke runs without network."""
    days = _smoke_weekdays(as_of)
    pool, _ = choose_pool(None)
    symbols = ["SPY", *US_SECTOR_ETF_TICKERS, *(spec.ticker for spec in pool)]
    seen: set[str] = set()
    for idx, symbol in enumerate(symbols):
        ticker = symbol.strip().upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        drift = 0.0003 + (idx % 7) * 0.00015
        base = 50.0 + (idx % 11) * 15.0
        bars = [
            PriceBar(
                date=day,
                close=round(base * math.exp(drift * step) * (1.0 + 0.015 * math.sin((step + idx) / 9.0)), 4),
                volume=1_000_000.0 + (step % 13) * 25_000.0,
            )
            for step, day in enumerate(days)
        ]
        write_cached_bars(ticker, bars, cache_dir=cache_dir)


def assert_report_shape(report: dict[str, Any]) -> None:
    decisions = report.get("final_decisions")
    if not isinstance(decisions, dict):
        raise RuntimeError("report_missing_final_decisions")
    recommendations = decisions.get("recommendations")
    if not isinstance(recommendations, list):
        raise RuntimeError("report_missing_recommendations")
    buckets = decisions.get("horizon_buckets")
    if not isinstance(buckets, dict):
        raise RuntimeError("report_missing_horizon_buckets")
    for horizon in REQUIRED_HORIZONS:
        if horizon not in buckets:
            raise RuntimeError(f"report_missing_horizon_bucket:{horizon}")


def assert_site_shape(site_dir: Path, report_json: Path, *, standalone: bool = False) -> None:
    expected = ["index.html", "archive.html", "feed.xml", "reports_index.json", report_json.name]
    missing = [name for name in expected if not (site_dir / name).exists()]
    if missing:
        raise RuntimeError(f"site_missing_files:{','.join(missing)}")
    index_html = (site_dir / "index.html").read_text(encoding="utf-8")
    report_pages = sorted(site_dir.glob("*-model-recommendations.html"))
    if not report_pages:
        raise RuntimeError("site_missing_report_html")
    report_html = report_pages[0].read_text(encoding="utf-8")
    if standalone:
        if "Advisory Research" not in index_html:
            raise RuntimeError("site_missing_advisory_heading")
        for heading in ("Sector ETF momentum screen", "Stock watchlist observations"):
            if heading not in report_html:
                raise RuntimeError(f"site_missing_research_section:{heading}")
        return
    for label in ("Long", "Medium", "Short"):
        if label not in index_html or label not in report_html:
            raise RuntimeError(f"site_missing_horizon_label:{label}")


def run_cross_repo_smoke(
    *,
    as_of: str,
    political_events: str | Path | None = None,
    political_watchlist: str | Path | None = None,
    ai_signal: str | Path | None = None,
    theme_momentum: str | Path | None = None,
    work_dir: str | Path | None = None,
    site_url: str = DEFAULT_SITE_URL,
) -> dict[str, Any]:
    cleanup_tmp = None
    if work_dir:
        root = Path(work_dir)
        root.mkdir(parents=True, exist_ok=True)
    else:
        cleanup_tmp = tempfile.TemporaryDirectory(prefix="qar-cross-repo-smoke-")
        root = Path(cleanup_tmp.name)
    output_dir = root / "artifacts"
    site_dir = root / "site"
    parsed_as_of = parse_date(as_of)
    cache_dir: Path | None = None
    if not political_events and not political_watchlist:
        cache_dir = root / "smoke_market_cache"
        _populate_smoke_market_cache(cache_dir, parsed_as_of)
    result = build_advisory_artifacts(
        as_of=parsed_as_of,
        cadence="weekly",
        political_events_path=political_events,
        political_watchlist_path=political_watchlist,
        ai_signal_path=ai_signal,
        theme_momentum_path=theme_momentum,
        market_confirmation_path=None,
        output_dir=output_dir,
        max_candidates=12,
        market_benchmark="SPY",
        market_max_symbols=80,
        market_request_pause_seconds=0,
        market_proxy_list=None,
        market_proxy_urls="",
        market_proxy_pool_url="",
        market_use_network=False,
        market_cache_dir=cache_dir,
        market_cache_max_age_days=14,
        site_output_dir=site_dir,
        site_url=site_url,
        feed_title=DEFAULT_FEED_TITLE,
        recover_site_archive=False,
    )
    report = json.loads(result.report_json.read_text(encoding="utf-8"))
    assert_report_shape(report)
    assert_site_shape(site_dir, result.report_json, standalone=cache_dir is not None)
    summary = {
        "as_of": result.as_of.isoformat(),
        "report": str(result.report_json),
        "site": str(site_dir),
        "recommendation_count": len(report.get("final_decisions", {}).get("recommendations", [])),
        "top_recommended_symbols": report.get("summary", {}).get("top_recommended_symbols", []),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if cleanup_tmp:
        cleanup_tmp.cleanup()
    return summary


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a deterministic cross-repository smoke test for advisory publishing.")
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--political-events", help="Optional political event CSV.")
    parser.add_argument("--political-watchlist", help="Optional political watchlist CSV.")
    parser.add_argument("--ai-signal", help="Optional research signal context JSON.")
    parser.add_argument("--theme-momentum")
    parser.add_argument("--work-dir", help="Optional directory to keep smoke artifacts.")
    parser.add_argument("--site-url", default=DEFAULT_SITE_URL)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_arg_parser().parse_args(argv)
    run_cross_repo_smoke(
        as_of=args.as_of,
        political_events=args.political_events,
        political_watchlist=args.political_watchlist,
        ai_signal=args.ai_signal,
        theme_momentum=args.theme_momentum,
        work_dir=args.work_dir,
        site_url=args.site_url,
    )


if __name__ == "__main__":
    main()
