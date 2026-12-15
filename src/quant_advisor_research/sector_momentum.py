from __future__ import annotations

import datetime as dt
import itertools
import math
from dataclasses import dataclass
from typing import Any

from .market_confirmation import PriceBar, daily_returns, stdev

MODEL_PRIMARY = "tsmom_12m"
MODEL_SHADOW = "residual_momentum_12m"
TOP3_EXPORT_SCHEMA_VERSION = "1"
DEFAULT_BENCHMARK = "SPY"
DEFAULT_EXCHANGE = "NYSE Arca"

DEFAULT_TSMOM_LOOKBACK_DAYS = 252
DEFAULT_TSMOM_MIN_OBSERVATIONS = 126
DEFAULT_RESIDUAL_MIN_OBSERVATIONS = 60
DEFAULT_SMA200_WINDOW = 200
DEFAULT_REALIZED_VOL_WINDOW = 20
DEFAULT_ELEVATED_VOL_THRESHOLD = 0.20
DEFAULT_ABSORPTION_WINDOW = 63
DEFAULT_ABSORPTION_MIN_OBSERVATIONS = 60
DEFAULT_ABSORPTION_MIN_ASSETS = 3
DEFAULT_TOP_N = 3


@dataclass(frozen=True)
class SectorETFSpec:
    ticker: str
    name: str
    sector_en: str
    sector_zh: str
    exchange: str = DEFAULT_EXCHANGE


US_SECTOR_ETFS: tuple[SectorETFSpec, ...] = (
    SectorETFSpec("XLB", "Materials Select Sector SPDR Fund", "Materials", "原材料"),
    SectorETFSpec("XLC", "Communication Services Select Sector SPDR Fund", "Communication Services", "通信服务"),
    SectorETFSpec("XLE", "Energy Select Sector SPDR Fund", "Energy", "能源"),
    SectorETFSpec("XLF", "Financial Select Sector SPDR Fund", "Financials", "金融"),
    SectorETFSpec("XLI", "Industrial Select Sector SPDR Fund", "Industrials", "工业"),
    SectorETFSpec("XLK", "Technology Select Sector SPDR Fund", "Information Technology", "信息技术"),
    SectorETFSpec("XLP", "Consumer Staples Select Sector SPDR Fund", "Consumer Staples", "必选消费"),
    SectorETFSpec("XLRE", "Real Estate Select Sector SPDR Fund", "Real Estate", "房地产"),
    SectorETFSpec("XLU", "Utilities Select Sector SPDR Fund", "Utilities", "公用事业"),
    SectorETFSpec("XLV", "Health Care Select Sector SPDR Fund", "Health Care", "医疗健康"),
    SectorETFSpec("XLY", "Consumer Discretionary Select Sector SPDR Fund", "Consumer Discretionary", "可选消费"),
)

US_SECTOR_ETF_BY_TICKER: dict[str, SectorETFSpec] = {spec.ticker: spec for spec in US_SECTOR_ETFS}
US_SECTOR_ETF_TICKERS: tuple[str, ...] = tuple(spec.ticker for spec in US_SECTOR_ETFS)


def _clean_bars(bars: list[PriceBar], *, as_of: dt.date | None = None) -> list[PriceBar]:
    deduped: dict[dt.date, PriceBar] = {}
    for bar in bars:
        if bar.close <= 0 or not math.isfinite(bar.close):
            continue
        if as_of is not None and bar.date > as_of:
            continue
        deduped[bar.date] = bar
    return [deduped[date] for date in sorted(deduped)]


def _interval_daily_returns(bars: list[PriceBar]) -> dict[tuple[dt.date, dt.date], float]:
    returns: dict[tuple[dt.date, dt.date], float] = {}
    for previous, current in itertools.pairwise(bars):
        if previous.close > 0 and current.close > 0:
            returns[(previous.date, current.date)] = current.close / previous.close - 1.0
    return returns


def compute_tsmom_12m(
    bars: list[PriceBar],
    *,
    lookback_days: int = DEFAULT_TSMOM_LOOKBACK_DAYS,
    min_observations: int = DEFAULT_TSMOM_MIN_OBSERVATIONS,
) -> tuple[float | None, int, bool]:
    """Compute 12-month total-return TSMOM (Moskowitz-Ooi-Pedersen, JFE 2012).

    Returns ``(tsmom_return, lookback_used, full_lookback)``.
    Requires at least ``min_observations + 1`` price bars (so at least
    ``min_observations`` return intervals).
    """

    cleaned = _clean_bars(bars)
    if len(cleaned) < min_observations + 1:
        return None, max(len(cleaned) - 1, 0), False
    if len(cleaned) >= lookback_days + 1:
        start_close = cleaned[-lookback_days - 1].close
        end_close = cleaned[-1].close
        return round(end_close / start_close - 1.0, 6), lookback_days, True
    lookback_used = len(cleaned) - 1
    start_close = cleaned[0].close
    end_close = cleaned[-1].close
    return round(end_close / start_close - 1.0, 6), lookback_used, False


def compute_residual_momentum(
    bars: list[PriceBar],
    benchmark_bars: list[PriceBar],
    *,
    lookback_days: int = DEFAULT_TSMOM_LOOKBACK_DAYS,
    min_observations: int = DEFAULT_RESIDUAL_MIN_OBSERVATIONS,
) -> dict[str, Any]:
    """Compute shadow Residual Momentum (Blitz-Huij-Martens, JEF 2011).

    Aligns return intervals by exact ``(prev_date, curr_date)`` pairs so missing
    trading days never mix multi-day returns with 1-day returns. Estimates OLS
    market-model ``r_i = alpha + beta * r_spy + eps`` on the earlier estimation
    window and scores out-of-sample standardized residuals
    ``sum(r_i - alpha - beta * r_spy) / (std(eps) * sqrt(n_score))`` on the
    trailing scoring window.
    """

    asset_returns = _interval_daily_returns(_clean_bars(bars))
    bench_returns = _interval_daily_returns(_clean_bars(benchmark_bars))
    common_intervals = sorted(set(asset_returns) & set(bench_returns))
    if lookback_days > 0 and len(common_intervals) > lookback_days:
        common_intervals = common_intervals[-lookback_days:]

    n = len(common_intervals)
    empty = {
        "score": None,
        "cumulative_residual_return": None,
        "beta_spy": None,
        "alpha_daily": None,
        "residual_vol_annualized": None,
        "observations": n,
        "estimation_observations": 0,
        "scoring_observations": 0,
    }
    if n < min_observations:
        return empty

    split = n // 2
    est_intervals = common_intervals[:split]
    score_intervals = common_intervals[split:]
    if len(est_intervals) < 20 or len(score_intervals) < 20:
        return empty

    est_xs = [bench_returns[key] for key in est_intervals]
    est_ys = [asset_returns[key] for key in est_intervals]
    mean_x = sum(est_xs) / len(est_xs)
    mean_y = sum(est_ys) / len(est_ys)
    var_x = sum((x - mean_x) ** 2 for x in est_xs)
    if var_x <= 1e-15:
        return empty

    cov_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(est_xs, est_ys))
    beta = cov_xy / var_x
    alpha = mean_y - beta * mean_x

    score_xs = [bench_returns[key] for key in score_intervals]
    score_ys = [asset_returns[key] for key in score_intervals]
    oos_residuals = [y - (alpha + beta * x) for x, y in zip(score_xs, score_ys)]
    resid_std = stdev(oos_residuals)
    cumulative_resid = 1.0
    for r in oos_residuals:
        cumulative_resid *= max(1.0 + r, 1e-9)
    cumulative_resid -= 1.0

    score = None if resid_std <= 1e-12 else round(sum(oos_residuals) / (resid_std * math.sqrt(len(oos_residuals))), 6)

    return {
        "score": score,
        "cumulative_residual_return": round(cumulative_resid, 6),
        "beta_spy": round(beta, 6),
        "alpha_daily": round(alpha, 8),
        "residual_vol_annualized": round(resid_std * math.sqrt(252.0), 6),
        "observations": n,
        "estimation_observations": len(est_intervals),
        "scoring_observations": len(score_intervals),
    }


def _jacobi_eigenvalues(matrix: list[list[float]], *, max_sweeps: int = 50, tol: float = 1e-12) -> list[float]:
    """Compute eigenvalues of a real symmetric matrix using Jacobi rotations (pure stdlib)."""

    n = len(matrix)
    if n == 0:
        return []
    if n == 1:
        return [matrix[0][0]]
    a = [row[:] for row in matrix]
    for _ in range(max_sweeps):
        max_off_diag = 0.0
        for p in range(n - 1):
            for q in range(p + 1, n):
                apq = a[p][q]
                max_off_diag = max(max_off_diag, abs(apq))
                if abs(apq) <= tol:
                    continue
                app = a[p][p]
                aqq = a[q][q]
                tau = (aqq - app) / (2.0 * apq)
                t = (1.0 / (tau + math.sqrt(1.0 + tau * tau))) if tau >= 0.0 else (
                    -1.0 / (-tau + math.sqrt(1.0 + tau * tau))
                )
                c = 1.0 / math.sqrt(1.0 + t * t)
                s = t * c
                a[p][p] = app - t * apq
                a[q][q] = aqq + t * apq
                a[p][q] = 0.0
                a[q][p] = 0.0
                for k in range(n):
                    if k == p or k == q:
                        continue
                    akp = a[k][p]
                    akq = a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[p][k] = a[k][p]
                    a[k][q] = s * akp + c * akq
                    a[q][k] = a[k][q]
        if max_off_diag <= tol:
            break
    return sorted((a[i][i] for i in range(n)), reverse=True)


def compute_absorption_ratio(
    bars_by_symbol: dict[str, list[PriceBar]],
    *,
    as_of: dt.date | None = None,
    window: int = DEFAULT_ABSORPTION_WINDOW,
    min_observations: int = DEFAULT_ABSORPTION_MIN_OBSERVATIONS,
    min_assets: int = DEFAULT_ABSORPTION_MIN_ASSETS,
    n_components: int | None = None,
) -> float | None:
    """Compute diagonal-shrunk Absorption Ratio (Kritzman et al. 2011) in pure stdlib.

    Uses Ledoit-Wolf-style diagonal shrinkage toward ``diag(S)`` on aligned
    daily sector returns. Returns ``None`` when insufficient aligned bars or
    assets exist.
    """

    return_maps: dict[str, dict[tuple[dt.date, dt.date], float]] = {}
    for symbol, bars in sorted(bars_by_symbol.items()):
        cleaned = _clean_bars(bars, as_of=as_of)
        rets = _interval_daily_returns(cleaned)
        if len(rets) >= min_observations:
            return_maps[symbol] = rets

    if len(return_maps) < min_assets:
        return None

    symbols = sorted(return_maps)
    common_intervals = sorted(set.intersection(*(set(return_maps[sym]) for sym in symbols)))
    if window > 0 and len(common_intervals) > window:
        common_intervals = common_intervals[-window:]

    t = len(common_intervals)
    p = len(symbols)
    if t < min_observations or p < min_assets:
        return None

    # Build T x P demeaned return matrix.
    raw = [[return_maps[sym][key] for sym in symbols] for key in common_intervals]
    means = [sum(raw[row][col] for row in range(t)) / t for col in range(p)]
    centered = [[raw[row][col] - means[col] for col in range(p)] for row in range(t)]

    # Sample covariance matrix S (1 / (T - 1)) and Ledoit-Wolf diagonal shrinkage intensity.
    denom = t - 1
    sample_cov: list[list[float]] = [[0.0] * p for _ in range(p)]
    for i in range(p):
        for j in range(i, p):
            cov_ij = sum(centered[k][i] * centered[k][j] for k in range(t)) / denom
            sample_cov[i][j] = cov_ij
            sample_cov[j][i] = cov_ij

    # Ledoit-Wolf shrinkage toward diagonal target F = diag(S):
    # delta = ||S - F||_F^2 = sum_{i != j} s_ij^2
    # pi_hat = sum_{i != j} (1 / T) * sum_k (z_ki * z_kj - s_ij)^2
    # shrinkage = clamp((pi_hat / T) / delta, 0, 1)
    delta = 0.0
    pi_sum = 0.0
    for i in range(p):
        for j in range(i + 1, p):
            s_ij = sample_cov[i][j]
            delta += 2.0 * (s_ij * s_ij)
            var_s_ij = sum((centered[k][i] * centered[k][j] - s_ij) ** 2 for k in range(t)) / t
            pi_sum += 2.0 * var_s_ij

    shrinkage = 1.0 if delta <= 1e-18 else max(0.0, min(1.0, (pi_sum / t) / delta))

    shrunk_cov: list[list[float]] = [[0.0] * p for _ in range(p)]
    for i in range(p):
        for j in range(p):
            if i == j:
                shrunk_cov[i][j] = sample_cov[i][j]
            else:
                shrunk_cov[i][j] = (1.0 - shrinkage) * sample_cov[i][j]

    eigenvalues = [max(val, 0.0) for val in _jacobi_eigenvalues(shrunk_cov)]
    total_variance = sum(eigenvalues)
    if total_variance <= 1e-18:
        return None

    k = n_components if n_components is not None else max(1, p // 5)
    k = max(1, min(k, p))
    ratio = sum(eigenvalues[:k]) / total_variance
    return round(max(0.0, min(1.0, ratio)), 6)


def compute_market_regime(
    spy_bars: list[PriceBar],
    *,
    sector_bars_by_symbol: dict[str, list[PriceBar]] | None = None,
    as_of: dt.date | None = None,
    benchmark: str = DEFAULT_BENCHMARK,
    sma_window: int = DEFAULT_SMA200_WINDOW,
    vol_window: int = DEFAULT_REALIZED_VOL_WINDOW,
    elevated_vol_threshold: float = DEFAULT_ELEVATED_VOL_THRESHOLD,
) -> dict[str, Any]:
    """Compute observable SPY market regime (SMA200 + 20d realized vol + optional Absorption Ratio).

    Explicitly avoids 2-State HMM, HRP, and PSR/DSR.
    """

    if benchmark.strip().upper() != DEFAULT_BENCHMARK:
        raise ValueError(f"sector_momentum market regime requires benchmark='{DEFAULT_BENCHMARK}', got {benchmark!r}")

    cleaned = _clean_bars(spy_bars, as_of=as_of)

    spy_vs_sma200_pct: float | None = None
    above_sma200: bool | None = None
    if len(cleaned) >= sma_window:
        sma200 = sum(bar.close for bar in cleaned[-sma_window:]) / sma_window
        if sma200 > 0:
            latest_close = cleaned[-1].close
            spy_vs_sma200_pct = round(latest_close / sma200 - 1.0, 6)
            above_sma200 = latest_close > sma200

    spy_realized_vol_20d: float | None = None
    if len(cleaned) >= vol_window + 1:
        rets = daily_returns(cleaned[-(vol_window + 1) :])
        if len(rets) >= 2:
            spy_realized_vol_20d = round(stdev(rets) * math.sqrt(252.0), 6)

    if above_sma200 is None or spy_realized_vol_20d is None:
        label = "insufficient_data"
    elif not above_sma200:
        label = "defensive_below_sma200"
    elif spy_realized_vol_20d >= elevated_vol_threshold:
        label = "elevated_vol_trend"
    else:
        label = "risk_on_trend"

    absorption_ratio: float | None = None
    if sector_bars_by_symbol:
        absorption_ratio = compute_absorption_ratio(sector_bars_by_symbol, as_of=as_of)

    return {
        "benchmark": DEFAULT_BENCHMARK,
        "spy_vs_sma200_pct": spy_vs_sma200_pct,
        "above_sma200": above_sma200,
        "spy_realized_vol_20d": spy_realized_vol_20d,
        "label": label,
        "absorption_ratio": absorption_ratio,
    }


def _build_entry(
    spec: SectorETFSpec,
    bars: list[PriceBar],
    spy_bars: list[PriceBar],
    *,
    lookback_days: int,
    min_observations: int,
    residual_min_observations: int,
) -> dict[str, Any]:
    partial_val, lookback_used, full_lookback = compute_tsmom_12m(
        bars,
        lookback_days=lookback_days,
        min_observations=min_observations,
    )
    # Never rank on less than the full lookback: a shorter window is not a 12-month return.
    tsmom_val = partial_val if full_lookback else None
    resid = compute_residual_momentum(
        bars,
        spy_bars,
        lookback_days=lookback_days,
        min_observations=residual_min_observations,
    )
    resid_full = resid["observations"] >= lookback_days
    if not bars:
        rank_status = "no_data"
    elif full_lookback:
        rank_status = "ranked"
    else:
        rank_status = "insufficient_history"
    return {
        "ticker": spec.ticker,
        "name": spec.name,
        "sector_en": spec.sector_en,
        "sector_zh": spec.sector_zh,
        "exchange": spec.exchange,
        "observations": len(bars),
        "lookback_used": lookback_used,
        "full_lookback": full_lookback,
        "rank_status": rank_status,
        "partial_return_unranked": None if full_lookback else partial_val,
        "tsmom_12m": tsmom_val,
        "positive_trend": bool(tsmom_val is not None and tsmom_val > 0.0),
        "tsmom_rank": None,
        "residual_momentum_score": resid["score"] if resid_full else None,
        "residual_momentum_rank": None,
        "residual_cumulative_return": resid["cumulative_residual_return"] if resid_full else None,
        "beta_spy": resid["beta_spy"] if resid_full else None,
        "residual_vol_annualized": resid["residual_vol_annualized"] if resid_full else None,
        "residual_observations": resid["observations"],
    }


def evaluate_sector_momentum(
    sector_bars_by_symbol: dict[str, list[PriceBar]],
    spy_bars: list[PriceBar],
    *,
    as_of: dt.date,
    benchmark: str = DEFAULT_BENCHMARK,
    lookback_days: int = DEFAULT_TSMOM_LOOKBACK_DAYS,
    min_observations: int = DEFAULT_TSMOM_MIN_OBSERVATIONS,
    residual_min_observations: int = DEFAULT_RESIDUAL_MIN_OBSERVATIONS,
    top_n: int = DEFAULT_TOP_N,
    universe: tuple[SectorETFSpec, ...] = US_SECTOR_ETFS,
) -> dict[str, Any]:
    """Evaluate primary TSMOM 12m + shadow Residual Momentum 12m + observable SPY regime."""

    if benchmark.strip().upper() != DEFAULT_BENCHMARK:
        raise ValueError(f"sector_momentum requires benchmark='{DEFAULT_BENCHMARK}', got {benchmark!r}")

    cleaned_spy = _clean_bars(spy_bars, as_of=as_of)
    cleaned_sectors = {
        spec.ticker: _clean_bars(sector_bars_by_symbol.get(spec.ticker, []), as_of=as_of)
        for spec in universe
    }

    market_regime = compute_market_regime(
        cleaned_spy,
        sector_bars_by_symbol=cleaned_sectors,
        as_of=as_of,
    )

    entries = [
        _build_entry(
            spec,
            cleaned_sectors[spec.ticker],
            cleaned_spy,
            lookback_days=lookback_days,
            min_observations=min_observations,
            residual_min_observations=residual_min_observations,
        )
        for spec in universe
    ]

    # Rank shadow Residual Momentum across all ETFs with a valid score.
    resid_ranked = sorted(
        (entry for entry in entries if entry["residual_momentum_score"] is not None),
        key=lambda item: (-float(item["residual_momentum_score"]), str(item["ticker"])),
    )
    for rank_idx, entry in enumerate(resid_ranked, start=1):
        entry["residual_momentum_rank"] = rank_idx

    # Filter & rank primary TSMOM (positive own-trend tsmom_12m > 0 only).
    positive_tsmom = sorted(
        (entry for entry in entries if entry["positive_trend"]),
        key=lambda item: (-float(item["tsmom_12m"]), str(item["ticker"])),
    )
    for rank_idx, entry in enumerate(positive_tsmom, start=1):
        entry["tsmom_rank"] = rank_idx

    top_candidates = positive_tsmom[:top_n]
    shadow_top = resid_ranked[:top_n]
    primary_tickers = [item["ticker"] for item in top_candidates]
    shadow_tickers = [item["ticker"] for item in shadow_top]

    # Sort full universe table deterministically: positive-trend TSMOM rank first, then remaining by tsmom_12m desc.
    universe_rankings = sorted(
        entries,
        key=lambda item: (
            0 if item["positive_trend"] else 1,
            -(float(item["tsmom_12m"]) if item["tsmom_12m"] is not None else -1e9),
            str(item["ticker"]),
        ),
    )

    return {
        "as_of": as_of.isoformat(),
        "benchmark": DEFAULT_BENCHMARK,
        "model_primary": MODEL_PRIMARY,
        "model_shadow": MODEL_SHADOW,
        "lookback_days": lookback_days,
        "min_observations": min_observations,
        "execution_allowed": False,
        "market_regime": market_regime,
        "positive_trend_count": len(positive_tsmom),
        "eligible_universe_count": sum(1 for item in entries if item["tsmom_12m"] is not None),
        "insufficient_history_tickers": [
            item["ticker"] for item in entries if item["rank_status"] == "insufficient_history"
        ],
        "universe_size": len(entries),
        "top_candidates": top_candidates,
        "shadow_top_candidates": shadow_top,
        "shadow_comparison": {
            "primary_top_tickers": primary_tickers,
            "shadow_top_tickers": shadow_tickers,
            "overlap_count": len(set(primary_tickers) & set(shadow_tickers)),
            "note": "Shadow Residual Momentum is recorded for out-of-sample comparison only and never replaces TSMOM as primary.",
        },
        "universe_rankings": universe_rankings,
    }


def _candidate_reason(candidate: dict[str, Any], market_regime: dict[str, Any]) -> str:
    tsmom = candidate.get("tsmom_12m")
    tsmom_str = f"{float(tsmom) * 100:+.1f}%" if isinstance(tsmom, (int, float)) else "n/a"
    resid_rank = candidate.get("residual_momentum_rank")
    resid_str = f"#{resid_rank}" if isinstance(resid_rank, int) else "n/a"
    regime_label = str(market_regime.get("label") or "unknown")
    return (
        f"Primary TSMOM 12m positive trend ({tsmom_str}, rank #{candidate.get('tsmom_rank')}); "
        f"shadow Residual Momentum rank {resid_str}; SPY regime {regime_label}."
    )


def build_top3_candidates_export(
    *,
    as_of: str | dt.date,
    sector_momentum: dict[str, Any],
    report_url: str,
) -> dict[str, Any]:
    """Build the structured Top-3 JSON export contract for downstream IRA consumption."""

    as_of_iso = as_of.isoformat() if isinstance(as_of, dt.date) else str(as_of)
    sm_as_of = str(sector_momentum.get("as_of") or "")
    if sm_as_of and sm_as_of != as_of_iso:
        raise ValueError(
            f"sector_momentum as_of ({sm_as_of}) does not match export as_of ({as_of_iso})"
        )
    regime = sector_momentum.get("market_regime") or {}
    market_regime_out = {
        "spy_vs_sma200_pct": regime.get("spy_vs_sma200_pct"),
        "above_sma200": regime.get("above_sma200"),
        "spy_realized_vol_20d": regime.get("spy_realized_vol_20d"),
        "label": str(regime.get("label") or "insufficient_data"),
        "absorption_ratio": regime.get("absorption_ratio"),
    }

    candidates_out: list[dict[str, Any]] = []
    for index, item in enumerate(sector_momentum.get("top_candidates", [])[:DEFAULT_TOP_N], start=1):
        candidates_out.append(
            {
                "as_of": as_of_iso,
                "ticker": str(item["ticker"]),
                "exchange": str(item.get("exchange") or DEFAULT_EXCHANGE),
                "rank": index,
                "reason": _candidate_reason(item, market_regime_out),
                "report_url": report_url,
                "tsmom_12m": item.get("tsmom_12m"),
                "residual_momentum_rank": item.get("residual_momentum_rank"),
                "execution_allowed": False,
            }
        )

    return {
        "schema_version": TOP3_EXPORT_SCHEMA_VERSION,
        "as_of": as_of_iso,
        "execution_allowed": False,
        "model_primary": str(sector_momentum.get("model_primary") or MODEL_PRIMARY),
        "model_shadow": str(sector_momentum.get("model_shadow") or MODEL_SHADOW),
        "market_regime": market_regime_out,
        "candidates": candidates_out,
    }
