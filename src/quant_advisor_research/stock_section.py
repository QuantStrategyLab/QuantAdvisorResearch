"""Stock watchlist section: multi-indicator observations with cited reasons.

Reading-only. Cards are research observations, never buy lists; ``execution_allowed`` is false.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any

from .market_confirmation import MarketConfirmationRow, PriceBar, compute_market_confirmation
from .stock_config import STOCK_BY_TICKER, STOCK_POOL, StockSpec
from .stock_events import FeedStatus, StockEvent
from .stock_llm import LlmSettings, summarise_cards
from .stock_scoring import (
    HORIZON_LABELS, HORIZON_WINDOWS, breadth_defense, compute_features, horizon_action, horizon_scores,
    pick_horizon, quant_scores, source_component, symbol_theme_component, theme_momentum,
)

MODEL = "multi_indicator_v1"
MAX_CARDS = 12
SNAPSHOT_POOL_SIZE = 60
PRICE_SOURCE = "Yahoo Finance daily prices (computed in this run)"
PRICE_URL = "https://finance.yahoo.com/quote/{ticker}/history"
ACTION_LABELS = {"leader": "Screen leader", "watch": "Watchlist"}
EVENT_LABELS = {
    "issuer_filing": "SEC filing", "company_news": "News headline", "public_mention": "Public mention",
    "policy_capital": "Policy or capital item", "procurement": "Procurement item", "regulatory_action": "Regulator item",
}
AI_BIAS_SCORES = {"positive": 0.5, "watch": 0.35}
WEIGHTS = {
    "short": "0.25 source + 0.30 theme + 0.45 market",
    "medium": "0.15 source + 0.40 theme + 0.45 quant, then 0.15 market",
    "long": "0.60 long context (AI bias if present, else quant) + 0.20 quant + 0.20 source, then 0.10 market",
}


def _pct(value: float | None) -> str:
    return f"{value * 100:+.1f}%" if value is not None else "n/a"


def choose_pool(snapshot_rows: dict[str, dict[str, Any]]) -> tuple[tuple[StockSpec, ...], str]:
    if not snapshot_rows:
        return STOCK_POOL, "curated_fallback"
    scores = quant_scores(snapshot_rows, {s: r["sector"] for s, r in snapshot_rows.items()})
    top = sorted(scores, key=lambda s: (-scores[s]["score"], s))[:SNAPSHOT_POOL_SIZE]
    specs = tuple(STOCK_BY_TICKER.get(s) or StockSpec(s, s, snapshot_rows[s]["sector"]) for s in top)
    return specs, "r1000_snapshot"


def _market_rows(
    pool: tuple[StockSpec, ...], bars: dict[str, list[PriceBar]], spy: list[PriceBar], as_of: dt.date
) -> dict[str, MarketConfirmationRow]:
    rows: dict[str, MarketConfirmationRow] = {}
    for spec in pool:
        row = compute_market_confirmation(spec.ticker, bars.get(spec.ticker, []), spy, data_source="yahoo_chart",
                                          requested_as_of=as_of)
        if row:
            rows[spec.ticker] = row
    return rows


def _event_reasons(events: list[StockEvent]) -> list[dict[str, Any]]:
    out = []
    for event in events[:3]:
        detail = f" ({event.detail})" if event.detail else ""
        out.append({
            "factor": "events",
            "text": f"{EVENT_LABELS.get(event.event_type, 'Event')}: {event.title}{detail}",
            "source_name": event.source_name, "source_url": event.source_url,
            "published_at": event.published_at, "first_seen_at": event.first_seen_at,
        })
    return out


def _computed(factor: str, text: str, ticker: str, generated_at: str) -> dict[str, Any]:
    return {"factor": factor, "text": text, "source_name": PRICE_SOURCE, "source_url": PRICE_URL.format(ticker=ticker),
            "published_at": generated_at[:10], "first_seen_at": generated_at}


def _reasons(
    ticker: str, events: list[StockEvent], feats: dict[str, Any], quant: dict[str, Any] | None,
    market: MarketConfirmationRow | None, theme_names: list[str], rank: dict[str, Any] | None, generated_at: str,
) -> list[dict[str, Any]]:
    reasons = _event_reasons(events)
    if quant:
        sector_note = "sector-normalised" if quant["sector_normalised"] else "pool-normalised"
        reasons.append(_computed(
            "quant_base",
            f"Multi-factor base ({sector_note} z={quant['composite_z']:+.2f}): 12-1 momentum {_pct(feats['mom_12_1'])}, "
            f"6-1 momentum {_pct(feats['mom_6_1'])}, gap to 200-day average {_pct(feats['sma200_gap'])}, "
            f"63-day volatility {feats['vol_63'] * 100:.0f}%.", ticker, generated_at))
    if rank and theme_names:
        reasons.append(_computed(
            "theme_momentum",
            f"Theme momentum: {rank['name']} ranks #{rank['rank']} (3-month breadth {rank['breadth_3m'] * 100:.0f}%); "
            f"exposure to {', '.join(theme_names)}.", ticker, generated_at))
    if market:
        reasons.append(_computed(
            "market_confirmation",
            f"Price confirmation: 5/20/63-day returns {_pct(market.return_5d)}/{_pct(market.return_20d)}/"
            f"{_pct(market.return_63d)}; versus SPY {_pct(market.relative_return_20d)} (20d), "
            f"{_pct(market.relative_return_63d)} (63d).", ticker, generated_at))
    return reasons


def _risks(
    ticker: str, events: list[StockEvent], feats: dict[str, Any], market: MarketConfirmationRow | None,
    defense: dict[str, Any], generated_at: str,
) -> list[dict[str, Any]]:
    risks = [
        {"text": f"Negative item: {e.title}", "source_name": e.source_name, "source_url": e.source_url}
        for e in events if e.direction == "bearish"
    ][:2]

    def computed(text: str) -> dict[str, Any]:
        return {"text": text, "source_name": PRICE_SOURCE, "source_url": PRICE_URL.format(ticker=ticker)}

    if (feats.get("vol_63") or 0) > 0.45:
        risks.append(computed(f"High volatility: 63-day annualised {feats['vol_63'] * 100:.0f}%."))
    if (feats.get("maxdd_126") or 0) < -0.25:
        risks.append(computed(f"Deep drawdown: {feats['maxdd_126'] * 100:.0f}% from the 126-day peak."))
    if (feats.get("sma200_gap") or 0) < 0:
        risks.append(computed("Trading below the 200-day average."))
    if market and market.volatility_21d > 0.60:
        risks.append(computed("Short-term volatility is elevated."))
    if defense.get("state") in {"soft_defense", "hard_defense"}:
        risks.append(computed(f"Market breadth is weak ({defense['state'].replace('_', ' ')})."))
    if not any(e.event_type != "company_news" for e in events):
        risks.append({"text": "No filing or official item in the last 90 days; the case rests on price and theme data.",
                      "source_name": "Event collectors", "source_url": ""})
    return risks


def _components(
    ticker: str, events: list[StockEvent], quant: dict[str, Any] | None, theme_score: float,
    market: MarketConfirmationRow | None, ai: dict[str, dict[str, Any]], as_of: dt.date,
) -> tuple[dict[str, float | None], int]:
    source, evidence, _risk = source_component(events, as_of)
    bias = str((ai.get(ticker) or {}).get("bias", ""))
    return ({"source": source, "theme": theme_score, "quant": quant["score"] if quant else None,
             "market": market.market_score if market else None, "ai": AI_BIAS_SCORES.get(bias)}, evidence)


def build_stock_section(
    *,
    as_of: dt.date,
    generated_at: str,
    pool: tuple[StockSpec, ...],
    pool_source: str,
    bars: dict[str, list[PriceBar]],
    spy_bars: list[PriceBar],
    events: list[StockEvent],
    feed_statuses: list[FeedStatus],
    snapshot_rows: dict[str, dict[str, Any]] | None = None,
    snapshot_reason: str = "not_configured",
    ai_bias: dict[str, dict[str, Any]] | None = None,
    llm: LlmSettings | None = None,
) -> dict[str, Any]:
    ai = ai_bias or {}
    sectors = {spec.ticker: spec.sector for spec in pool}
    feats = {s: (snapshot_rows or {}).get(s) or compute_features(bars.get(s, [])) for s in sectors}
    quant_base = snapshot_rows if snapshot_rows else feats
    sector_map = {s: r["sector"] for s, r in snapshot_rows.items()} if snapshot_rows else sectors
    quant = quant_scores(quant_base, sector_map)
    market = _market_rows(pool, bars, spy_bars, as_of)
    ranks = theme_momentum({s: bars[s] for s in sectors if s in bars})
    defense = breadth_defense(quant_base)
    by_symbol: dict[str, list[StockEvent]] = defaultdict(list)
    for event in events:
        by_symbol[event.symbol].append(event)
    cards = [c for spec in pool if (c := _card(spec, by_symbol[spec.ticker], feats[spec.ticker], quant.get(spec.ticker),
                                               market.get(spec.ticker), ranks, ai, defense, as_of, generated_at))]
    rank = {"leader": 0, "watch": 1}
    cards.sort(key=lambda c: (rank[c["action"]], -c["score"], c["ticker"]))
    cards = summarise_cards(cards[:MAX_CARDS], llm or LlmSettings())
    failed = [s.feed_id for s in feed_statuses if not s.ok]
    last_bars = [bars[s][-1].date.isoformat() for s in sectors if bars.get(s)]
    return {
        "title": "Stock watchlist observations", "model": MODEL, "as_of": as_of.isoformat(),
        "data_as_of": max(last_bars) if last_bars else None, "execution_allowed": False,
        "benchmark": "SPY", "weights": dict(WEIGHTS),
        "pool": {"source": pool_source, "size": len(pool), "r1000_snapshot": snapshot_reason},
        "breadth_defense": defense, "top_themes": sorted(ranks.values(), key=lambda t: t["rank"])[:5],
        "feeds": {"total": len(feed_statuses), "failed": len(failed), "failed_ids": failed[:20]},
        "events_in_window": len(events), "ai_signal": {"used": bool(ai)}, "llm": (llm or LlmSettings()).public(),
        "scored_count": sum(1 for s in sectors if feats[s].get("eligible")),
        "insufficient_history_tickers": [s for s in sectors if not feats[s].get("eligible")],
        "watchlist": [c["ticker"] for c in cards], "cards": cards,
    }


def _card(
    spec: StockSpec, events: list[StockEvent], feats: dict[str, Any], quant: dict[str, Any] | None,
    market: MarketConfirmationRow | None, ranks: dict[str, dict[str, Any]], ai: dict[str, dict[str, Any]],
    defense: dict[str, Any], as_of: dt.date, generated_at: str,
) -> dict[str, Any] | None:
    ticker = spec.ticker
    theme_score, theme_names, best = symbol_theme_component(ticker, ranks)
    comps, _evidence = _components(ticker, events, quant, theme_score, market, ai, as_of)
    scores = horizon_scores(comps)
    actions = {h: horizon_action(h, scores[h], comps) for h in scores}
    horizon = pick_horizon(scores, actions)
    if actions[horizon] == "skip":
        return None
    accepted = sorted((e for e in events if e.accepted), key=lambda e: e.published_at, reverse=True)
    reasons = _reasons(ticker, accepted, feats, quant, market, theme_names, best, generated_at)
    if not reasons:
        return None
    return {
        "ticker": ticker, "name": spec.name, "sector": spec.sector, "action": actions[horizon],
        "action_label": ACTION_LABELS[actions[horizon]], "horizon": horizon, "horizon_label": HORIZON_LABELS[horizon],
        "horizon_window": HORIZON_WINDOWS[horizon], "score": scores[horizon], "scores": scores, "actions": actions,
        "components": {k: (round(v, 3) if v is not None else None) for k, v in comps.items()},
        "themes": theme_names, "reasons": reasons, "risks": _risks(ticker, accepted, feats, market, defense, generated_at),
        "as_of": as_of.isoformat(),
    }
