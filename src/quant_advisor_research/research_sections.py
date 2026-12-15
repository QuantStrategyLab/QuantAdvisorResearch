"""Reading-only research sections: a sector-ETF momentum screen and a large-cap stock screen.

Both sections are research views for a reader. They never feed trading configuration, never
read broker data and never carry execution permission (``execution_allowed`` is always false).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .market_confirmation import PriceBar, fetch_bars_with_cache, load_cached_bars
from .sector_momentum import (
    DEFAULT_BENCHMARK,
    DEFAULT_TSMOM_LOOKBACK_DAYS,
    DEFAULT_TSMOM_MIN_OBSERVATIONS,
    _clean_bars,
    compute_tsmom_12m,
)

SECTIONS_SCHEMA_VERSION = "1"
DISCLAIMER = "Research only, not investment advice, not a trading instruction"
STOCK_SCREEN_MODEL = "tsmom_12m"
STOCK_WATCHLIST_SIZE = 5
# Fail loudly when the data is unusable rather than publishing a near-empty report.
MIN_ETF_SYMBOLS_WITH_DATA = 8
MIN_STOCK_SYMBOLS_WITH_DATA = 15
PRIMARY_SOURCES = frozenset({"yahoo_chart", "yahoo_chart_proxy"})


@dataclass(frozen=True)
class StockSpec:
    ticker: str
    name: str


# Fixed, documented large-cap universe (docs/research-sections.md). Changing it is a code change.
STOCK_UNIVERSE: tuple[StockSpec, ...] = (
    StockSpec("AAPL", "Apple"),
    StockSpec("MSFT", "Microsoft"),
    StockSpec("NVDA", "NVIDIA"),
    StockSpec("AMZN", "Amazon"),
    StockSpec("GOOGL", "Alphabet"),
    StockSpec("META", "Meta Platforms"),
    StockSpec("AVGO", "Broadcom"),
    StockSpec("TSLA", "Tesla"),
    StockSpec("BRK-B", "Berkshire Hathaway"),
    StockSpec("JPM", "JPMorgan Chase"),
    StockSpec("V", "Visa"),
    StockSpec("MA", "Mastercard"),
    StockSpec("LLY", "Eli Lilly"),
    StockSpec("UNH", "UnitedHealth Group"),
    StockSpec("JNJ", "Johnson & Johnson"),
    StockSpec("XOM", "Exxon Mobil"),
    StockSpec("CVX", "Chevron"),
    StockSpec("WMT", "Walmart"),
    StockSpec("COST", "Costco"),
    StockSpec("PG", "Procter & Gamble"),
    StockSpec("KO", "Coca-Cola"),
    StockSpec("PEP", "PepsiCo"),
    StockSpec("HD", "Home Depot"),
    StockSpec("ORCL", "Oracle"),
    StockSpec("CRM", "Salesforce"),
    StockSpec("ADBE", "Adobe"),
    StockSpec("NFLX", "Netflix"),
    StockSpec("AMD", "Advanced Micro Devices"),
    StockSpec("CSCO", "Cisco Systems"),
    StockSpec("ABBV", "AbbVie"),
)
STOCK_TICKERS: tuple[str, ...] = tuple(spec.ticker for spec in STOCK_UNIVERSE)


class InsufficientMarketDataError(RuntimeError):
    """Raised when too little price data is available to publish a trustworthy report."""


def load_bars_with_provenance(
    symbol: str,
    *,
    as_of: dt.date,
    use_network: bool,
    proxy_urls: list[str],
    cache_dir: str | Path | None,
    cache_max_age_days: int,
) -> tuple[list[PriceBar], dict[str, Any]]:
    """Load bars and keep the data source and any degradation instead of dropping them."""

    bars: list[PriceBar] = []
    source = "unavailable"
    warning = ""
    if use_network:
        try:
            bars, source, warning = fetch_bars_with_cache(
                symbol,
                as_of=as_of,
                proxy_urls=proxy_urls,
                cache_dir=cache_dir,
                cache_max_age_days=cache_max_age_days,
            )
        except Exception as exc:  # noqa: BLE001 - one symbol failing must degrade, not abort.
            warning = f"fetch_failed:{type(exc).__name__}"
    else:
        bars = load_cached_bars(symbol, as_of=as_of, cache_dir=cache_dir, max_age_days=cache_max_age_days)
        source = "cache" if bars else "unavailable"
        warning = "network_disabled_cache_only" if bars else "network_disabled_no_cache"
    cleaned = _clean_bars(bars, as_of=as_of)
    return cleaned, {
        "symbol": symbol,
        "source": source if cleaned else "unavailable",
        "warning": warning,
        "bar_count": len(cleaned),
        "last_bar_date": cleaned[-1].date.isoformat() if cleaned else None,
        "degraded": bool(warning) or source not in PRIMARY_SOURCES or not cleaned,
    }


def _rank_stock_entry(spec: StockSpec, bars: list[PriceBar], spy_return: float | None) -> dict[str, Any]:
    value, lookback_used, full = compute_tsmom_12m(
        bars,
        lookback_days=DEFAULT_TSMOM_LOOKBACK_DAYS,
        min_observations=DEFAULT_TSMOM_MIN_OBSERVATIONS,
    )
    if not bars:
        status = "no_data"
    elif full:
        status = "ranked"
    else:
        status = "insufficient_history"
    ranked_value = value if full else None
    return {
        "ticker": spec.ticker,
        "name": spec.name,
        "rank_status": status,
        "observations": len(bars),
        "lookback_used": lookback_used,
        "tsmom_12m": ranked_value,
        "relative_to_spy_12m": (
            round(ranked_value - spy_return, 6) if ranked_value is not None and spy_return is not None else None
        ),
        "positive_trend": bool(ranked_value is not None and ranked_value > 0.0),
        "rank": None,
    }


def evaluate_stock_screen(
    bars_by_symbol: dict[str, list[PriceBar]],
    spy_bars: list[PriceBar],
    *,
    as_of: dt.date,
    universe: tuple[StockSpec, ...] = STOCK_UNIVERSE,
    watchlist_size: int = STOCK_WATCHLIST_SIZE,
) -> dict[str, Any]:
    """Deterministic 12-month momentum screen over a fixed large-cap universe."""

    spy_value, _, spy_full = compute_tsmom_12m(
        _clean_bars(spy_bars, as_of=as_of),
        lookback_days=DEFAULT_TSMOM_LOOKBACK_DAYS,
        min_observations=DEFAULT_TSMOM_MIN_OBSERVATIONS,
    )
    spy_return = spy_value if spy_full else None
    entries = [
        _rank_stock_entry(spec, _clean_bars(bars_by_symbol.get(spec.ticker, []), as_of=as_of), spy_return)
        for spec in universe
    ]
    ranked = sorted(
        (entry for entry in entries if entry["tsmom_12m"] is not None),
        key=lambda item: (-float(item["tsmom_12m"]), str(item["ticker"])),
    )
    for position, entry in enumerate(ranked, start=1):
        entry["rank"] = position
    watchlist = [entry["ticker"] for entry in ranked if entry["positive_trend"]][:watchlist_size]
    order = {entry["ticker"]: index for index, entry in enumerate(ranked)}
    entries.sort(key=lambda item: (order.get(item["ticker"], len(order)), str(item["ticker"])))
    return {
        "as_of": as_of.isoformat(),
        "model": STOCK_SCREEN_MODEL,
        "benchmark": DEFAULT_BENCHMARK,
        "benchmark_tsmom_12m": spy_return,
        "lookback_days": DEFAULT_TSMOM_LOOKBACK_DAYS,
        "execution_allowed": False,
        "universe_size": len(entries),
        "ranked_count": len(ranked),
        "insufficient_history_tickers": [e["ticker"] for e in entries if e["rank_status"] == "insufficient_history"],
        "watchlist": watchlist,
        "entries": entries,
    }


def require_enough_data(records: list[dict[str, Any]], *, minimum: int, label: str) -> None:
    usable = sum(1 for record in records if record["bar_count"] > 0)
    if usable < minimum:
        raise InsufficientMarketDataError(
            f"{label}: only {usable} symbols have price data, at least {minimum} are required"
        )


def _etf_section(sector_momentum: dict[str, Any]) -> dict[str, Any]:
    entries = [
        {
            "ticker": item.get("ticker"),
            "name": item.get("name"),
            "sector": item.get("sector_en"),
            "rank_status": item.get("rank_status", "ranked" if item.get("full_lookback") else "insufficient_history"),
            "observations": item.get("observations"),
            "tsmom_12m": item.get("tsmom_12m"),
            "tsmom_rank": item.get("tsmom_rank"),
            "residual_momentum_score": item.get("residual_momentum_score"),
            "residual_momentum_rank": item.get("residual_momentum_rank"),
        }
        for item in sector_momentum.get("universe_rankings", [])
        if isinstance(item, dict)
    ]
    watchlist = [str(item["ticker"]) for item in sector_momentum.get("top_candidates", []) if isinstance(item, dict)]
    return {
        "title": "Sector ETF momentum screen",
        "model_primary": sector_momentum.get("model_primary"),
        "model_shadow": sector_momentum.get("model_shadow"),
        "benchmark": sector_momentum.get("benchmark", DEFAULT_BENCHMARK),
        "lookback_days": sector_momentum.get("lookback_days"),
        "market_regime": sector_momentum.get("market_regime", {}),
        "watchlist": watchlist,
        "insufficient_history_tickers": list(sector_momentum.get("insufficient_history_tickers", [])),
        "entries": entries,
    }


def _stock_section(stock_screen: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": "Large-cap stock momentum screen",
        "model": stock_screen["model"],
        "benchmark": stock_screen["benchmark"],
        "benchmark_tsmom_12m": stock_screen.get("benchmark_tsmom_12m"),
        "lookback_days": stock_screen["lookback_days"],
        "universe": "fixed large-cap list (see docs/research-sections.md)",
        "watchlist": list(stock_screen["watchlist"]),
        "insufficient_history_tickers": list(stock_screen["insufficient_history_tickers"]),
        "entries": list(stock_screen["entries"]),
    }


def build_research_sections(
    *,
    as_of: dt.date,
    generated_at: str,
    sector_momentum: dict[str, Any],
    stock_screen: dict[str, Any] | None,
    provenance: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble the published sections with separate data-as-of and generation times."""

    last_dates = [str(item["last_bar_date"]) for item in provenance if item.get("last_bar_date")]
    degraded = [item for item in provenance if item.get("degraded")]
    sections: dict[str, Any] = {
        "schema_version": SECTIONS_SCHEMA_VERSION,
        "disclaimer": DISCLAIMER,
        "execution_allowed": False,
        "report_as_of": as_of.isoformat(),
        "data_as_of": max(last_dates) if last_dates else None,
        "generated_at": generated_at,
        "etf_section": _etf_section(sector_momentum),
        "data_provenance": {"symbols": provenance, "degraded": degraded},
    }
    if stock_screen is not None:
        sections["stock_section"] = _stock_section(stock_screen)
    return sections
