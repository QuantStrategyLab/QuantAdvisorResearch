"""Scoring for the stock module: the old QAR blend rebuilt on free inputs.

Components (each 0..1): source (event weights x confidence x freshness), theme momentum,
quant base (Russell 1000 feature set, sector-normalised), market confirmation (5/20/63-day,
relative to SPY) and an optional AI bias. They are blended over short, medium and long
horizons with the weights and gates of the original QAR.
"""

from __future__ import annotations

import datetime as dt
import math
import statistics
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from .market_confirmation import PriceBar
from .stock_config import THEME_BY_ID, THEME_EXPOSURE, StockSpec
from .stock_events import CONFIDENCE_WEIGHTS, EVENT_WEIGHTS, StockEvent

HORIZON_WINDOWS = {"short": "1-10 trading days", "medium": "2-12 weeks", "long": "1-3 years"}
HORIZON_LABELS = {"short": "Short term", "medium": "Medium term", "long": "Long term"}
THRESHOLDS = {"short": 0.60, "medium": 0.52, "long": 0.62}
MIN_HISTORY_DAYS = 252
MIN_ADV20_USD = 20_000_000.0
SOFT_BREADTH, HARD_BREADTH = 0.55, 0.35
MIN_SECTOR_PEERS = 4
FACTORS = ("mom_6_1", "mom_12_1", "sma200_gap", "vol_63", "maxdd_126")


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def _skip_return(closes: Sequence[float], skip: int, lookback: int) -> float | None:
    if len(closes) <= skip + lookback:
        return None
    start, end = closes[-1 - skip - lookback], closes[-1 - skip]
    return end / start - 1.0 if start > 0 else None


def compute_features(bars: Sequence[PriceBar]) -> dict[str, Any]:
    """Feature set of the Russell 1000 multi-factor snapshot, computed from daily bars."""

    ordered = sorted((bar for bar in bars if bar.close > 0), key=lambda bar: bar.date)
    closes = [bar.close for bar in ordered]
    out: dict[str, Any] = {name: None for name in FACTORS}
    out.update(close=closes[-1] if closes else None, history_days=len(closes), adv20_usd=None, eligible=False)
    if not closes:
        return out
    if len(ordered) >= 20:
        out["adv20_usd"] = sum(bar.close * bar.volume for bar in ordered[-20:]) / 20
    out["mom_6_1"] = _skip_return(closes, 21, 126)
    out["mom_12_1"] = _skip_return(closes, 21, 252)
    if len(closes) >= 200:
        out["sma200_gap"] = closes[-1] / (sum(closes[-200:]) / 200) - 1.0
    if len(closes) >= 64:
        rets = [closes[i] / closes[i - 1] - 1.0 for i in range(len(closes) - 63, len(closes))]
        out["vol_63"] = statistics.pstdev(rets) * math.sqrt(252)
    if len(closes) >= 126:
        window, peak, worst = closes[-126:], 0.0, 0.0
        for price in window:
            peak = max(peak, price)
            worst = min(worst, price / peak - 1.0)
        out["maxdd_126"] = worst
    values = [out[name] for name in FACTORS]
    out["eligible"] = bool(
        len(closes) >= MIN_HISTORY_DAYS
        and out["adv20_usd"] is not None
        and out["adv20_usd"] >= MIN_ADV20_USD
        and all(value is not None for value in values)
    )
    return out


def _zscores(values: dict[str, float]) -> dict[str, float]:
    if len(values) < 2:
        return {key: 0.0 for key in values}
    mean, std = statistics.fmean(values.values()), statistics.pstdev(values.values())
    return {key: (value - mean) / std if std > 1e-12 else 0.0 for key, value in values.items()}


def quant_scores(features: dict[str, dict[str, Any]], sectors: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Sector-normalised multi-factor composite in 0..1 for eligible symbols."""

    eligible = {sym: f for sym, f in features.items() if f.get("eligible")}
    by_sector: dict[str, list[str]] = defaultdict(list)
    for sym in eligible:
        by_sector[sectors.get(sym, "")].append(sym)
    out: dict[str, dict[str, Any]] = {}
    pool_z = {name: _zscores({s: f[name] for s, f in eligible.items()}) for name in FACTORS}
    for sector, members in by_sector.items():
        use_sector = len(members) >= MIN_SECTOR_PEERS
        for name in FACTORS:
            z = _zscores({s: eligible[s][name] for s in members}) if use_sector else pool_z[name]
            for sym in members:
                out.setdefault(sym, {"z": {}, "sector_normalised": use_sector})["z"][name] = z[sym]
    for entry in out.values():
        z = entry["z"]
        composite = (z["mom_6_1"] + z["mom_12_1"] + z["sma200_gap"] - z["vol_63"] + z["maxdd_126"]) / 5
        entry["composite_z"] = round(composite, 3)
        entry["score"] = round(clamp((composite + 1.5) / 3.0), 3)
    return out


def breadth_defense(features: dict[str, dict[str, Any]]) -> dict[str, Any]:
    gaps = [f["sma200_gap"] for f in features.values() if f.get("sma200_gap") is not None]
    if not gaps:
        return {"breadth": None, "state": "insufficient_data"}
    breadth = sum(1 for gap in gaps if gap > 0) / len(gaps)
    state = "hard_defense" if breadth < HARD_BREADTH else "soft_defense" if breadth < SOFT_BREADTH else "normal"
    return {"breadth": round(breadth, 3), "state": state, "symbols": len(gaps),
            "soft_threshold": SOFT_BREADTH, "hard_threshold": HARD_BREADTH}


def _interval(closes: Sequence[float], lookback: int, skip: int = 0) -> float | None:
    return _skip_return(closes, skip, lookback)


def theme_momentum(bars_by_symbol: dict[str, list[PriceBar]]) -> dict[str, dict[str, Any]]:
    """Theme ranking from the exposure map (12-1, 6-1, 3-month blend less vol and drawdown)."""

    metrics: dict[str, float] = {}
    for sym, bars in bars_by_symbol.items():
        closes = [bar.close for bar in sorted(bars, key=lambda b: b.date) if bar.close > 0]
        parts = [(_interval(closes, 252, 21), 0.40), (_interval(closes, 126, 21), 0.35), (_interval(closes, 63), 0.25)]
        usable = [(v, w) for v, w in parts if v is not None]
        if not usable:
            continue
        momentum = sum(v * w for v, w in usable) / sum(w for _v, w in usable)
        feats = compute_features(bars)
        vol, dd = feats.get("vol_63") or 0.0, abs(min(feats.get("maxdd_126") or 0.0, 0.0))
        metrics[sym] = momentum - 0.15 * vol - 0.25 * dd
    ranks: dict[str, dict[str, Any]] = {}
    for theme_id, theme in THEME_BY_ID.items():
        members = [s for s, themes in THEME_EXPOSURE.items() if theme_id in themes and s in metrics]
        if members:
            breadth = sum(1 for s in members if (_interval(
                [b.close for b in sorted(bars_by_symbol[s], key=lambda b: b.date)], 63) or 0) > 0) / len(members)
            score = statistics.fmean(metrics[s] for s in members) + 0.10 * (breadth - 0.5)
            ranks[theme_id] = {"theme_id": theme_id, "name": theme.name, "score": round(score, 4),
                               "breadth_3m": round(breadth, 3), "members": sorted(members)}
    ordered = sorted(ranks.values(), key=lambda item: (-item["score"], item["theme_id"]))
    for position, item in enumerate(ordered, start=1):
        item["rank"] = position
        item["percentile"] = 1.0 if len(ordered) == 1 else round(1 - (position - 1) / (len(ordered) - 1), 3)
    return ranks


def symbol_theme_component(
    symbol: str, ranks: dict[str, dict[str, Any]]
) -> tuple[float, list[str], dict[str, Any] | None]:
    """Best theme percentile, theme names (best first) and the best-ranked theme entry."""

    themes = sorted((ranks[t] for t in THEME_EXPOSURE.get(symbol, ()) if t in ranks), key=lambda item: item["rank"])
    if not themes:
        return 0.0, [], None
    return float(themes[0]["percentile"]), [t["name"] for t in themes], themes[0]


def freshness_bonus(published: str, as_of: dt.date) -> int:
    age = (as_of - dt.date.fromisoformat(published[:10])).days
    return 2 if age <= 7 else 1 if age <= 30 else 0


def source_component(events: list[StockEvent], as_of: dt.date) -> tuple[float, int, int]:
    """Event weight x source confidence x freshness; returns (score, evidence_points, risk_points)."""

    seen: set[str] = set()
    evidence, risk, best = 0, 0, 0.0
    levels = {"high": 1.0, "medium": 0.75, "low": 0.25}
    for event in events:
        if not event.accepted or event.source_url in seen:
            continue
        seen.add(event.source_url)
        evidence += EVENT_WEIGHTS.get(event.event_type, 0) + CONFIDENCE_WEIGHTS.get(event.confidence, 0)
        evidence += freshness_bonus(event.published_at, as_of)
        risk += 2 if event.direction == "bearish" else 0
        best = max(best, levels.get(event.confidence, 0.1))
    if not seen:
        return 0.0, 0, 0
    return round(clamp(evidence / 18) * 0.65 + best * 0.35, 3), evidence, risk


def horizon_scores(c: dict[str, float | None]) -> dict[str, float]:
    """Old QAR blend: short is market-led, medium theme-led, long context-led."""

    source, theme, quant = c["source"] or 0.0, c["theme"] or 0.0, c["quant"] or 0.0
    market, ai = c["market"], c["ai"]
    long_ctx = ai if ai is not None else quant
    short = source if market is None else source * 0.25 + theme * 0.30 + market * 0.45
    medium = source * 0.15 + theme * 0.40 + quant * 0.45
    long_base = long_ctx * 0.60 + quant * 0.20 + source * 0.20
    if market is not None:
        medium = medium * 0.85 + market * 0.15
        long_base = long_base * 0.90 + market * 0.10
    return {"short": round(short, 3), "medium": round(medium, 3), "long": round(long_base, 3)}


def horizon_action(horizon: str, score: float, c: dict[str, float | None]) -> str:
    """Gates of the original QAR: 'leader' (old 'recommend'), 'watch' or 'skip'."""

    source, theme, quant = c["source"] or 0.0, c["theme"] or 0.0, c["quant"] or 0.0
    market = c["market"]
    long_ctx = c["ai"] if c["ai"] is not None else quant
    if horizon == "short":
        if market is None:
            return "skip"
        if score >= THRESHOLDS["short"] and market >= 0.55 and theme >= 0.35 and (source >= 0.35 or market >= 0.70):
            return "leader"
        return "watch" if score >= 0.45 and market >= 0.45 and (source >= 0.35 or theme >= 0.35) else "skip"
    if horizon == "medium":
        if score >= THRESHOLDS["medium"] and theme >= 0.35 and quant >= 0.35:
            return "leader"
        return "watch" if score >= 0.38 and (theme >= 0.35 or quant >= 0.35 or source >= 0.35) else "skip"
    if score >= THRESHOLDS["long"] and long_ctx >= 0.50 and (quant >= 0.35 or source >= 0.35):
        return "leader"
    return "watch" if score >= 0.45 and long_ctx >= 0.35 else "skip"


def pick_horizon(scores: dict[str, float], actions: dict[str, str]) -> str:
    rank = {"leader": 2, "watch": 1, "skip": 0}
    return max(("medium", "long", "short"), key=lambda h: (rank[actions[h]], scores[h]))


def pool_names(pool: tuple[StockSpec, ...]) -> dict[str, str]:
    return {spec.ticker: spec.name for spec in pool}
