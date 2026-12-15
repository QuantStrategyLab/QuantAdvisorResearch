"""Reading-only research sections: a sector-ETF momentum screen and a multi-indicator stock watchlist.

Both sections are research views for a reader. They never feed trading configuration, never
read broker data and never carry execution permission (``execution_allowed`` is always false).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from .market_confirmation import PriceBar, fetch_bars_with_cache, load_cached_bars
from .sector_momentum import DEFAULT_BENCHMARK, _clean_bars

SECTIONS_SCHEMA_VERSION = "1"
DISCLAIMER = "Research only, not investment advice, not a trading instruction"
# Fail loudly when the data is unusable rather than publishing a near-empty report.
MIN_ETF_SYMBOLS_WITH_DATA = 8
MIN_STOCK_SYMBOLS_WITH_DATA = 15
PRIMARY_SOURCES = frozenset({"yahoo_chart", "yahoo_chart_proxy"})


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
        sections["stock_section"] = stock_screen
    return sections
