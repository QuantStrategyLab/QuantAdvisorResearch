from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import pytest

from quant_advisor_research import advisory_report as advisory_report_module
from quant_advisor_research import build_pipeline as build_pipeline_module
from quant_advisor_research import market_confirmation as market_confirmation_module
from quant_advisor_research.advisory_report import build_advisory_report
from quant_advisor_research.build_pipeline import build_advisory_artifacts
from quant_advisor_research.contracts import validate_advisory_report
from quant_advisor_research.market_confirmation import PriceBar, fetch_yahoo_bars, write_cached_bars
from quant_advisor_research.recommendation_reason import format_empty_recommendation_reason
from quant_advisor_research.research_sections import InsufficientMarketDataError
from quant_advisor_research.stock_config import STOCK_TICKERS
from quant_advisor_research.recommendation_review import (
    build_recommendation_review,
    render_recommendation_review_markdown,
)
from quant_advisor_research.sector_momentum import (
    MODEL_PRIMARY,
    MODEL_SHADOW,
    US_SECTOR_ETF_TICKERS,
    build_top3_candidates_export,
    compute_absorption_ratio,
    compute_market_regime,
    compute_residual_momentum,
    compute_tsmom_12m,
    evaluate_sector_momentum,
)


def _trading_dates(end_date: dt.date, count: int) -> list[dt.date]:
    dates: list[dt.date] = []
    current = end_date
    while len(dates) < count:
        if current.weekday() < 5:
            dates.append(current)
        current -= dt.timedelta(days=1)
    dates.reverse()
    return dates


def _bars_from_daily_returns(
    dates: list[dt.date], returns: list[float], *, start_price: float = 100.0
) -> list[PriceBar]:
    assert len(dates) == len(returns) + 1
    bars = [PriceBar(date=dates[0], close=start_price, volume=1_000_000.0)]
    price = start_price
    for date, ret in zip(dates[1:], returns):
        price *= 1.0 + ret
        bars.append(PriceBar(date=date, close=round(price, 6), volume=1_000_000.0))
    return bars


def test_tsmom_12m_filters_positive_trend_and_handles_insufficient_history() -> None:
    as_of = dt.date(2026, 5, 29)
    dates = _trading_dates(as_of, 260)

    up_bars = _bars_from_daily_returns(dates, [0.001] * 259)
    val, lookback_used, full = compute_tsmom_12m(up_bars)
    assert val is not None and val > 0.25
    assert lookback_used == 252
    assert full is True

    down_bars = _bars_from_daily_returns(dates, [-0.0005] * 259)
    val_down, _, _ = compute_tsmom_12m(down_bars)
    assert val_down is not None and val_down < 0.0

    short_bars = _bars_from_daily_returns(dates[:50], [0.001] * 49)
    val_short, _, full_short = compute_tsmom_12m(short_bars)
    assert val_short is None
    assert full_short is False


def test_residual_momentum_uses_oos_scoring_window_and_exact_interval_alignment() -> None:
    as_of = dt.date(2026, 5, 29)
    dates = _trading_dates(as_of, 260)
    spy_rets = [0.0005 + 0.009 * math.sin(i * 0.45) + 0.004 * math.cos(i * 1.1) for i in range(259)]
    spy_bars = _bars_from_daily_returns(dates, spy_rets)

    # 1. Separate estimation vs scoring windows: constant drift over whole window does NOT change score.
    base_rets = [0.7 * r + 0.0015 * math.sin(i * 2.1) for i, r in enumerate(spy_rets)]
    shifted_rets = [r + 0.001 for r in base_rets]
    base_res = compute_residual_momentum(_bars_from_daily_returns(dates, base_rets), spy_bars)
    shifted_res = compute_residual_momentum(_bars_from_daily_returns(dates, shifted_rets), spy_bars)
    assert base_res["beta_spy"] == pytest.approx(0.7, abs=0.05)
    assert base_res["score"] == pytest.approx(shifted_res["score"], abs=1e-4)

    # 2. Trailing positive residual outperformance (recent half outperforms estimation-window baseline).
    accel_rets = [
        (0.6 * r + 0.001 * math.sin(i * 2.3)) if i < 130 else (0.0012 + 0.6 * r + 0.001 * math.sin(i * 2.3))
        for i, r in enumerate(spy_rets)
    ]
    decel_rets = [
        (0.6 * r + 0.001 * math.sin(i * 2.3)) if i < 130 else (-0.0012 + 0.6 * r + 0.001 * math.sin(i * 2.3))
        for i, r in enumerate(spy_rets)
    ]
    accel_res = compute_residual_momentum(_bars_from_daily_returns(dates, accel_rets), spy_bars)
    decel_res = compute_residual_momentum(_bars_from_daily_returns(dates, decel_rets), spy_bars)
    assert accel_res["score"] is not None and accel_res["score"] > 2.0
    assert decel_res["score"] is not None and decel_res["score"] < -2.0

    # 3. Exact (prev_date, curr_date) alignment: dropping every 5th ETF bar from identical SPY prices
    # must NOT distort beta away from 1.0 or fabricate residual score.
    gapped_etf_bars = [bar for idx, bar in enumerate(spy_bars) if idx % 5 != 2]
    gapped_res = compute_residual_momentum(gapped_etf_bars, spy_bars)
    assert gapped_res["beta_spy"] == pytest.approx(1.0, abs=1e-6)
    assert gapped_res["score"] is None  # zero residual variance when identical to SPY on aligned intervals.


def test_market_regime_labels_all_observable_states() -> None:
    as_of = dt.date(2026, 5, 29)
    dates = _trading_dates(as_of, 220)

    # 1. risk_on_trend: above SMA200, low 20d realized vol (< 20%).
    calm_up = _bars_from_daily_returns(dates, [0.0006 + 0.002 * math.sin(i) for i in range(219)])
    regime_on = compute_market_regime(calm_up, as_of=as_of)
    assert regime_on["above_sma200"] is True
    assert regime_on["spy_vs_sma200_pct"] is not None and regime_on["spy_vs_sma200_pct"] > 0
    assert regime_on["spy_realized_vol_20d"] is not None and regime_on["spy_realized_vol_20d"] < 0.20
    assert regime_on["label"] == "risk_on_trend"
    assert regime_on["absorption_ratio"] is None

    # 2. elevated_vol_trend: above SMA200, high 20d realized vol (>= 20%).
    elevated_rets = [0.0008] * 195 + [0.02 if i % 2 == 0 else -0.018 for i in range(24)]
    regime_vol = compute_market_regime(_bars_from_daily_returns(dates, elevated_rets), as_of=as_of)
    assert regime_vol["above_sma200"] is True
    assert regime_vol["spy_realized_vol_20d"] is not None and regime_vol["spy_realized_vol_20d"] >= 0.20
    assert regime_vol["label"] == "elevated_vol_trend"

    # 3. defensive_below_sma200: below SMA200.
    down = _bars_from_daily_returns(dates, [-0.0008 + 0.001 * math.sin(i) for i in range(219)])
    regime_def = compute_market_regime(down, as_of=as_of)
    assert regime_def["above_sma200"] is False
    assert regime_def["spy_vs_sma200_pct"] is not None and regime_def["spy_vs_sma200_pct"] < 0
    assert regime_def["label"] == "defensive_below_sma200"

    # 4. insufficient_data: fewer than 200 bars.
    short = _bars_from_daily_returns(dates[:50], [0.0005] * 49)
    regime_short = compute_market_regime(short, as_of=as_of)
    assert regime_short["above_sma200"] is None
    assert regime_short["label"] == "insufficient_data"


def test_absorption_ratio_distinguishes_concentration_and_returns_none_when_insufficient() -> None:
    as_of = dt.date(2026, 5, 29)
    dates = _trading_dates(as_of, 80)

    # Strongly correlated common factor across 5 sectors -> high absorption ratio.
    common = [0.01 * math.sin(i * 0.6) + 0.005 * math.cos(i * 1.3) for i in range(79)]
    corr_bars = {
        f"S{k}": _bars_from_daily_returns(dates, [common[i] + 0.0005 * math.sin(i * (k + 2)) for i in range(79)])
        for k in range(5)
    }
    ar_high = compute_absorption_ratio(corr_bars, as_of=as_of)
    assert ar_high is not None
    assert 0.5 < ar_high <= 1.0

    # Nearly orthogonal sectors -> lower absorption ratio.
    indep_bars = {
        f"S{k}": _bars_from_daily_returns(
            dates, [0.01 * math.sin(2.0 * math.pi * (k + 1) * i / 79.0) for i in range(79)]
        )
        for k in range(5)
    }
    ar_low = compute_absorption_ratio(indep_bars, as_of=as_of)
    assert ar_low is not None
    assert 0.0 < ar_low < ar_high

    # Insufficient bars -> None (null in JSON).
    short_bars = {sym: bars[:30] for sym, bars in corr_bars.items()}
    assert compute_absorption_ratio(short_bars, as_of=as_of) is None


def test_evaluate_sector_momentum_keeps_tsmom_primary_and_shadow_separate() -> None:
    as_of = dt.date(2026, 5, 29)
    dates = _trading_dates(as_of, 260)
    spy_rets = [0.0005 + 0.006 * math.sin(i * 0.5) for i in range(259)]
    spy_bars = _bars_from_daily_returns(dates, spy_rets)

    # Give XLK, XLE, XLF, XLI positive TSMOM; give remaining sectors negative TSMOM.
    sector_bars: dict[str, list[PriceBar]] = {}
    drifts = {
        "XLK": 0.0014,
        "XLE": 0.0011,
        "XLF": 0.0008,
        "XLI": 0.0005,
        "XLB": -0.0008,
        "XLC": -0.0009,
        "XLP": -0.0010,
        "XLRE": -0.0011,
        "XLU": -0.0012,
        "XLV": -0.0013,
        "XLY": -0.0014,
    }
    for idx, ticker in enumerate(US_SECTOR_ETF_TICKERS):
        drift = drifts[ticker]
        rets = [drift + 0.9 * spy_rets[i] + 0.002 * math.sin(i * (idx + 1.3)) for i in range(259)]
        sector_bars[ticker] = _bars_from_daily_returns(dates, rets)

    result = evaluate_sector_momentum(sector_bars, spy_bars, as_of=as_of)
    assert result["model_primary"] == MODEL_PRIMARY
    assert result["model_shadow"] == MODEL_SHADOW
    assert result["execution_allowed"] is False
    assert result["positive_trend_count"] == 4
    assert [c["ticker"] for c in result["top_candidates"]] == ["XLK", "XLE", "XLF"]
    for item in result["top_candidates"]:
        assert item["tsmom_12m"] > 0
        assert isinstance(item["residual_momentum_rank"], int)
    assert result["market_regime"]["absorption_ratio"] is not None

    export = build_top3_candidates_export(
        as_of=as_of,
        sector_momentum=result,
        report_url="https://example.invalid/2026-05-29-model-recommendations.html",
    )
    assert export["schema_version"] == "1"
    assert export["as_of"] == "2026-05-29"
    assert export["execution_allowed"] is False
    assert export["model_primary"] == "tsmom_12m"
    assert export["model_shadow"] == "residual_momentum_12m"
    assert set(export["market_regime"]) == {
        "spy_vs_sma200_pct",
        "above_sma200",
        "spy_realized_vol_20d",
        "label",
        "absorption_ratio",
    }
    assert len(export["candidates"]) == 3
    for rank_idx, candidate in enumerate(export["candidates"], start=1):
        assert candidate["as_of"] == "2026-05-29"
        assert candidate["exchange"] == "NYSE Arca"
        assert candidate["rank"] == rank_idx
        assert candidate["execution_allowed"] is False
        assert candidate["tsmom_12m"] > 0
        assert isinstance(candidate["residual_momentum_rank"], int)
        assert candidate["report_url"].endswith("2026-05-29-model-recommendations.html")
        assert candidate["reason"]


def test_standalone_build_pipeline_with_cached_sector_etfs_emits_top3_and_site(tmp_path: Path) -> None:
    as_of = dt.date(2026, 5, 30)
    dates = _trading_dates(dt.date(2026, 5, 29), 260)
    cache_dir = tmp_path / "market-cache"
    spy_rets = [0.0004 + 0.005 * math.sin(i * 0.4) for i in range(259)]
    write_cached_bars("SPY", _bars_from_daily_returns(dates, spy_rets), cache_dir=cache_dir)

    for idx, ticker in enumerate(US_SECTOR_ETF_TICKERS):
        drift = 0.0012 - idx * 0.00025
        rets = [drift + 0.8 * spy_rets[i] + 0.002 * math.cos(i * (idx + 1.1)) for i in range(259)]
        write_cached_bars(ticker, _bars_from_daily_returns(dates, rets), cache_dir=cache_dir)
    for idx, ticker in enumerate(STOCK_TICKERS):
        rets = [0.0008 - idx * 0.00003 + 0.9 * spy_rets[i] for i in range(259)]
        write_cached_bars(ticker, _bars_from_daily_returns(dates, rets), cache_dir=cache_dir)

    result = build_advisory_artifacts(
        as_of=as_of,
        cadence="weekly",
        output_dir=tmp_path / "artifacts",
        market_use_network=False,
        market_cache_dir=cache_dir,
        recommendation_review=True,
        site_output_dir=tmp_path / "site",
        site_url="https://example.invalid/advisor",
    )

    report = json.loads(result.report_json.read_text(encoding="utf-8"))
    validate_advisory_report(report)
    assert report["policy"]["execution_allowed"] is False
    assert report["summary"]["source_mode"] == "standalone_sector_etf"
    assert len(report["final_decisions"]["recommendations"]) == 3
    assert report["sector_momentum"]["model_primary"] == "tsmom_12m"
    assert report["sector_momentum"]["model_shadow"] == "residual_momentum_12m"
    assert report["market_regime"]["label"] == "risk_on_trend"

    md_text = result.report_md.read_text(encoding="utf-8")
    assert "tsmom_12m" in md_text
    assert "residual_momentum_12m" in md_text
    assert "Research only, not investment advice, not a trading instruction" in md_text
    assert "Stock watchlist observations" in md_text
    assert report["research_sections"]["stock_section"]["execution_allowed"] is False

    assert result.top3_candidates_json is not None and result.top3_candidates_json.is_file()
    assert result.top3_candidates_latest_json is not None and result.top3_candidates_latest_json.is_file()
    top3 = json.loads(result.top3_candidates_latest_json.read_text(encoding="utf-8"))
    assert top3["execution_allowed"] is False
    assert len(top3["candidates"]) == 3
    assert (tmp_path / "site" / result.top3_candidates_json.name).is_file()
    assert (tmp_path / "site" / "top3_candidates_latest.json").is_file()
    assert (tmp_path / "site" / "index.html").is_file()


def test_forward_review_ledger_reports_beat_spy_rate_mean_excess_and_matured_weeks(tmp_path: Path) -> None:
    cache_dir = tmp_path / "market-cache"
    # 25 trading days starting Mon 2026-01-05.
    dates = _trading_dates(dt.date(2026, 2, 10), 26)
    write_cached_bars("SPY", _bars_from_daily_returns(dates, [0.001] * 25), cache_dir=cache_dir)
    # XLK outperforms SPY; XLE underperforms SPY.
    write_cached_bars("XLK", _bars_from_daily_returns(dates, [0.004] * 25), cache_dir=cache_dir)
    write_cached_bars("XLE", _bars_from_daily_returns(dates, [-0.002] * 25), cache_dir=cache_dir)

    report_w1 = tmp_path / "advisory_report_2026-01-04.json"
    report_w1.write_text(
        json.dumps(
            {
                "as_of": "2026-01-03",
                "generated_at": "2026-01-04T13:00:00Z",
                "cadence": "weekly",
                "summary": {"source_mode": "standalone_sector_etf"},
                "sector_momentum": {"model_primary": "tsmom_12m"},
                "final_decisions": {
                    "recommendations": [
                        {
                            "symbol": "XLK",
                            "name": "Tech",
                            "primary_horizon": "medium",
                            "primary_horizon_label": "Medium term",
                        },
                        {
                            "symbol": "XLE",
                            "name": "Energy",
                            "primary_horizon": "medium",
                            "primary_horizon_label": "Medium term",
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    report_w2 = tmp_path / "advisory_report_2026-01-11.json"
    report_w2.write_text(
        json.dumps(
            {
                "as_of": "2026-01-10",
                "generated_at": "2026-01-11T13:00:00Z",
                "cadence": "weekly",
                "summary": {"source_mode": "standalone_sector_etf"},
                "sector_momentum": {"model_primary": "tsmom_12m"},
                "final_decisions": {
                    "recommendations": [
                        {"symbol": "XLK", "name": "Tech", "primary_horizon": "medium", "primary_horizon_label": "Medium term"},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    review = build_recommendation_review(
        report_paths=[report_w1, report_w2],
        as_of=dt.date(2026, 2, 10),
        benchmark="SPY",
        cache_dir=cache_dir,
        cache_max_age_days=60,
        use_network=False,
    )

    # All 3 items matured across 2 distinct publication weeks; 2 beat SPY (XLK twice), 1 lagged (XLE).
    assert review["policy"]["execution_allowed"] is False
    assert review["summary"]["matured_weeks"] == 2
    assert review["summary"]["beat_spy_rate"] == pytest.approx(2 / 3, abs=1e-6)
    assert review["summary"]["mean_excess_return"] is not None
    assert review["summary"]["by_horizon"]["medium"]["matured_weeks"] == 2
    assert review["summary"]["by_horizon"]["medium"]["beat_spy_rate"] == pytest.approx(2 / 3, abs=1e-6)
    for item in review["review_items"]:
        assert item["start_price_date"] >= item["report_as_of"]
        assert isinstance(item["beat_spy"], bool)
    md = render_recommendation_review_markdown(review)
    assert "Matured weeks: 2" in md
    assert "Share beating SPY" in md
    assert "Trading costs, slippage and taxes are ignored" in md
    assert "overlapping" in md


def test_v2_review_enforces_strict_next_day_aligned_dates_v2_isolation_and_iso_weeks(tmp_path: Path) -> None:
    cache_dir = tmp_path / "market-cache"
    # Mon 2026-01-05 .. Tue 2026-02-10
    dates = _trading_dates(dt.date(2026, 2, 10), 27)
    spy_bars = _bars_from_daily_returns(dates, [0.002] * 26)
    write_cached_bars("SPY", spy_bars, cache_dir=cache_dir)
    # XLK has identical prices to SPY, except missing the first trading bar after publication!
    write_cached_bars("XLK", [bar for bar in spy_bars if bar.date != dt.date(2026, 1, 6)], cache_dir=cache_dir)
    # Legacy pick MU outperforms SPY strongly — must NOT contaminate V2 summary!
    write_cached_bars("MU", _bars_from_daily_returns(dates, [0.01] * 26), cache_dir=cache_dir)

    # V2 report published on Monday 2026-01-05 (must strictly start AFTER 2026-01-05 -> 2026-01-07 since 01-06 missing in XLK).
    v2_w1 = tmp_path / "advisory_report_2026-01-03.json"
    v2_w1.write_text(
        json.dumps(
            {
                "as_of": "2026-01-03",
                "generated_at": "2026-01-05T18:00:00Z",
                "cadence": "weekly",
                "summary": {"source_mode": "standalone_sector_etf"},
                "sector_momentum": {"model_primary": "tsmom_12m"},
                "final_decisions": {
                    "recommendations": [
                        {
                            "symbol": "XLK",
                            "name": "Tech",
                            "primary_horizon": "medium",
                            "primary_horizon_label": "Medium term",
                            "tsmom_12m": 0.2,
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    # Second V2 report for a DIFFERENT ISO week (as_of=2026-01-10) rebuilt on the SAME day (2026-01-12).
    v2_w2 = tmp_path / "advisory_report_2026-01-10.json"
    v2_w2.write_text(
        json.dumps(
            {
                "as_of": "2026-01-10",
                "generated_at": "2026-01-12T18:00:00Z",
                "cadence": "weekly",
                "summary": {"source_mode": "standalone_sector_etf"},
                "sector_momentum": {"model_primary": "tsmom_12m"},
                "final_decisions": {
                    "recommendations": [
                        {
                            "symbol": "XLK",
                            "name": "Tech",
                            "primary_horizon": "medium",
                            "primary_horizon_label": "Medium term",
                            "tsmom_12m": 0.2,
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    # Legacy report in the same review batch.
    legacy = tmp_path / "advisory_report_2025-12-27.json"
    legacy.write_text(
        json.dumps(
            {
                "as_of": "2025-12-27",
                "generated_at": "2026-01-05T18:00:00Z",
                "cadence": "weekly",
                "final_decisions": {
                    "recommendations": [
                        {"symbol": "MU", "name": "Micron", "primary_horizon": "medium", "primary_horizon_label": "Medium term"}
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    review = build_recommendation_review(
        report_paths=[v2_w1, v2_w2, legacy],
        as_of=dt.date(2026, 2, 10),
        benchmark="SPY",
        cache_dir=cache_dir,
        cache_max_age_days=60,
        use_network=False,
    )

    v2_item_1 = review["review_items"][0]
    # Strictly after Monday 2026-01-05, aligned with XLK missing 2026-01-06 -> 2026-01-07!
    assert v2_item_1["start_price_date"] == "2026-01-07"
    assert v2_item_1["relative_return"] == 0.0
    assert v2_item_1["beat_spy"] is False
    # V2 summary must exclude legacy MU outperformance -> beat_spy_rate == 0.0, matured_weeks == 2 (ISO weeks 1 & 2).
    assert review["summary"]["forward_ledger_scope"] == "tsmom_12m"
    assert review["summary"]["matured_weeks"] == 2
    assert review["summary"]["beat_spy_rate"] == 0.0
    assert review["summary"]["mean_excess_return"] == 0.0

    # Non-SPY benchmark must NOT populate beat_spy / beat_spy_rate.
    write_cached_bars("QQQ", spy_bars, cache_dir=cache_dir)
    qqq_review = build_recommendation_review(
        report_paths=[v2_w1],
        as_of=dt.date(2026, 2, 10),
        benchmark="QQQ",
        cache_dir=cache_dir,
        cache_max_age_days=60,
        use_network=False,
    )
    assert qqq_review["review_items"][0]["beat_spy"] is None
    assert qqq_review["summary"]["beat_spy_rate"] is None


def test_yahoo_parser_never_mixes_adjclose_and_raw_close(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [1735776000, 1735862400, 1735948800],
                    "indicators": {
                        "quote": [{"close": [100.0, 200.0, 102.0], "volume": [1000, 1000, 1000]}],
                        "adjclose": [{"adjclose": [95.0, None, 97.0]}],
                    },
                }
            ]
        }
    }
    monkeypatch.setattr(
        market_confirmation_module,
        "open_request",
        lambda *_args, **_kwargs: json.dumps(payload).encode("utf-8"),
    )
    bars = fetch_yahoo_bars("XLK", as_of=dt.date(2026, 5, 30))
    # Middle bar with None adjclose must be skipped rather than falling back to raw close 200.0.
    assert [bar.close for bar in bars] == [95.0, 97.0]


def test_advisory_report_rejects_future_or_executable_sector_momentum_and_non_spy_benchmark() -> None:
    with pytest.raises(ValueError, match="after report as_of"):
        build_advisory_report(
            as_of="2026-01-04",
            cadence="weekly",
            sector_momentum={"as_of": "2026-06-03", "execution_allowed": False, "benchmark": "SPY"},
        )
    with pytest.raises(ValueError, match="execution_allowed must be false"):
        build_advisory_report(
            as_of="2026-05-30",
            cadence="weekly",
            sector_momentum={"as_of": "2026-05-30", "execution_allowed": True, "benchmark": "SPY"},
        )
    with pytest.raises(ValueError, match="benchmark='SPY'"):
        compute_market_regime([], benchmark="QQQ")
    with pytest.raises(ValueError, match="benchmark='SPY'"):
        evaluate_sector_momentum({}, [], as_of=dt.date(2026, 5, 30), benchmark="QQQ")


def test_empty_cache_and_all_negative_trend_reasons_are_accurate(tmp_path: Path) -> None:
    as_of = dt.date(2026, 5, 30)
    # 1. Empty cache is a real failure: fail loudly instead of publishing an empty report.
    with pytest.raises(InsufficientMarketDataError):
        build_advisory_artifacts(
            as_of=as_of,
            cadence="weekly",
            output_dir=tmp_path / "empty",
            market_use_network=False,
            market_cache_dir=tmp_path / "no-cache",
        )

    # 2. All sectors priced & all negative TSMOM -> defensive negative-trend explanation.
    cache_dir = tmp_path / "neg-cache"
    dates = _trading_dates(dt.date(2026, 5, 29), 260)
    write_cached_bars("SPY", _bars_from_daily_returns(dates, [-0.0006] * 259), cache_dir=cache_dir)
    for ticker in US_SECTOR_ETF_TICKERS:
        write_cached_bars(ticker, _bars_from_daily_returns(dates, [-0.0008] * 259), cache_dir=cache_dir)
    for ticker in STOCK_TICKERS:
        write_cached_bars(ticker, _bars_from_daily_returns(dates, [-0.0008] * 259), cache_dir=cache_dir)
    neg_res = build_advisory_artifacts(
        as_of=as_of,
        cadence="weekly",
        output_dir=tmp_path / "neg",
        market_use_network=False,
        market_cache_dir=cache_dir,
    )
    neg_report = json.loads(neg_res.report_json.read_text(encoding="utf-8"))
    assert neg_report["final_decisions"]["recommendations"] == []
    neg_reason = format_empty_recommendation_reason(neg_report)
    assert "negative 12-month TSMOM trend" in neg_reason
    assert "AI signal" not in neg_reason


def test_pipeline_locks_existing_as_of_preserves_archive_top3_and_latest_does_not_regress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache_dir = tmp_path / "cache"
    dates = _trading_dates(dt.date(2026, 5, 29), 260)
    spy_rets = [0.0004 + 0.005 * math.sin(i * 0.4) for i in range(259)]
    write_cached_bars("SPY", _bars_from_daily_returns(dates, spy_rets), cache_dir=cache_dir)
    for idx, ticker in enumerate(US_SECTOR_ETF_TICKERS):
        drift = 0.0012 - idx * 0.0002
        write_cached_bars(
            ticker,
            _bars_from_daily_returns(dates, [drift + 0.8 * r for r in spy_rets]),
            cache_dir=cache_dir,
        )
    for ticker in STOCK_TICKERS:
        rets = [0.0005 + 0.8 * r for r in spy_rets]
        write_cached_bars(ticker, _bars_from_daily_returns(dates, rets), cache_dir=cache_dir)

    out_dir = tmp_path / "out"
    first = build_advisory_artifacts(
        as_of=dt.date(2026, 5, 30),
        cadence="weekly",
        output_dir=out_dir,
        market_use_network=False,
        market_cache_dir=cache_dir,
    )
    first_report = json.loads(first.report_json.read_text(encoding="utf-8"))
    first_top3 = json.loads(first.top3_candidates_json.read_text(encoding="utf-8"))

    # Rerunning same as_of with empty cache must preserve locked report & recommendations.
    second = build_advisory_artifacts(
        as_of=dt.date(2026, 5, 30),
        cadence="weekly",
        output_dir=out_dir,
        market_use_network=False,
        market_cache_dir=tmp_path / "empty-cache",
    )
    second_report = json.loads(second.report_json.read_text(encoding="utf-8"))
    assert second_report["generated_at"] == first_report["generated_at"]
    assert second_report["final_decisions"]["recommendations"] == first_report["final_decisions"]["recommendations"]
    assert json.loads(second.top3_candidates_json.read_text(encoding="utf-8")) == first_top3

    # Publishing an older backfill (2026-05-23) with 2026-05-30 recovered must keep both dated files
    # AND keep top3_candidates_latest.json pointing to 2026-05-30 (never regressing to 2026-05-23).
    monkeypatch.setattr(build_pipeline_module, "recover_published_reports", lambda **_: [first.report_json])
    site_dir = tmp_path / "site"
    build_advisory_artifacts(
        as_of=dt.date(2026, 5, 23),
        cadence="weekly",
        output_dir=tmp_path / "backfill",
        market_use_network=False,
        market_cache_dir=cache_dir,
        site_output_dir=site_dir,
        site_url="https://example.invalid/advisor",
        recover_site_archive=True,
    )
    assert (site_dir / "top3_candidates_2026-05-23.json").is_file()
    assert (site_dir / "top3_candidates_2026-05-30.json").is_file()
    latest = json.loads((site_dir / "top3_candidates_latest.json").read_text(encoding="utf-8"))
    assert latest["as_of"] == "2026-05-30"


def test_advisory_report_cli_standalone_loads_sector_momentum(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    dates = _trading_dates(dt.date(2026, 5, 29), 260)
    write_cached_bars("SPY", _bars_from_daily_returns(dates, [0.0005] * 259), cache_dir=cache_dir)
    for idx, ticker in enumerate(US_SECTOR_ETF_TICKERS):
        write_cached_bars(ticker, _bars_from_daily_returns(dates, [0.001 - idx * 0.0001] * 259), cache_dir=cache_dir)

    out_json = tmp_path / "report.json"
    out_md = tmp_path / "report.md"
    advisory_report_module.main(
        [
            "--as-of",
            "2026-05-30",
            "--cadence",
            "weekly",
            "--market-cache-dir",
            str(cache_dir),
            "--market-no-network",
            "--output-json",
            str(out_json),
            "--output-md",
            str(out_md),
        ]
    )
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    validate_advisory_report(payload)
    assert payload["summary"]["source_mode"] == "standalone_sector_etf"
    assert len(payload["final_decisions"]["recommendations"]) == 3
    assert payload["sector_momentum"]["model_primary"] == "tsmom_12m"


def test_top3_export_rejects_mismatched_as_of_date() -> None:
    with pytest.raises(ValueError, match="does not match export as_of"):
        build_top3_candidates_export(
            as_of=dt.date(2026, 6, 7),
            sector_momentum={
                "as_of": "2026-05-30",
                "execution_allowed": False,
                "market_regime": {},
                "top_candidates": [],
            },
            report_url="https://quantstrategylab.github.io/QuantAdvisorResearch/advisory_report_2026-06-07.html",
        )


def test_standalone_reason_displays_20d_vol_and_disclaimer_en_method_link() -> None:
    from quant_advisor_research._html_renderer import METHOD_DOC_URL, _method_disclaimer_section
    from quant_advisor_research.advisory_report import _build_sector_momentum_outputs

    recs, _ = _build_sector_momentum_outputs(
        {
            "as_of": "2026-12-05",
            "market_regime": {
                "label": "defensive_below_sma200",
                "spy_realized_vol_20d": 0.184,
            },
            "universe_rankings": [
                {
                    "ticker": "XLE",
                    "name": "Energy Select Sector SPDR Fund",
                    "tsmom_12m": 0.409,
                    "positive_trend": True,
                    "residual_momentum_score": -1.06,
                    "residual_momentum_rank": 10,
                }
            ],
            "top_candidates": [{"ticker": "XLE"}],
        }
    )
    assert len(recs) == 1
    assert "20d annualised volatility" in recs[0]["reasons"][0]
    assert "18.4%" in recs[0]["reasons"][0]

    disclaimer_html = _method_disclaimer_section()
    assert f'class="method-link" href="{METHOD_DOC_URL}">Method documentation' in disclaimer_html



