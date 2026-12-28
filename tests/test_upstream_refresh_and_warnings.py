from __future__ import annotations

from pathlib import Path

from quant_advisor_research.advisory_report import build_advisory_report


def test_advisory_report_surfaces_zero_entity_matches_and_fallback_market_warnings(tmp_path: Path) -> None:
    events_path = tmp_path / "political_events.csv"
    events_path.write_text(
        "\n".join(
            [
                "event_id,event_date,symbol,event_type,direction,confidence,source_url,notes",
                "e1,2026-05-28,NVDA,public_mention,bullish,high,https://example.gov/e1,Unverified alias match",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    watchlist_path = tmp_path / "watchlist.csv"
    watchlist_path.write_text(
        "symbol,name,bucket,research_status,thesis,source_url\nNVDA,NVIDIA,ai,active,gpu,https://example.gov/w1\n",
        encoding="utf-8",
    )
    market_path = tmp_path / "market_confirmation.csv"
    market_path.write_text(
        "\n".join(
            [
                "as_of,symbol,return_20d,return_63d,relative_return_20d,relative_return_63d,volatility_21d,drawdown_63d,volume_zscore,market_score,data_source",
                "2026-05-29,NVDA,0.05,0.10,0.02,0.04,0.25,-0.04,0.5,0.65,theme_momentum_fallback",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    report = build_advisory_report(
        political_events_path=events_path,
        political_watchlist_path=watchlist_path,
        as_of="2026-05-30",
        cadence="weekly",
        market_confirmation_path=market_path,
    )

    warnings = report["summary"]["data_quality_warnings"]
    assert "political_events_no_company_entity_matches" in warnings
    assert "market_confirmation_fallback_only" in warnings
