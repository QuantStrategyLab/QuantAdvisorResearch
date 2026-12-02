from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import sys

from scripts import refresh_upstream_context as refresh
from quant_advisor_research.advisory_report import build_advisory_report


def test_target_snapshot_generated_at_clamps_to_canonical_reference_time() -> None:
    as_of = dt.date(2026, 12, 5)
    after_cutoff = dt.datetime(2026, 12, 6, 13, 0, tzinfo=dt.UTC)
    assert refresh.target_snapshot_generated_at(as_of, now=after_cutoff) == "2026-12-06T00:00:00Z"

    before_cutoff = dt.datetime(2026, 12, 5, 22, 30, tzinfo=dt.UTC)
    assert refresh.target_snapshot_generated_at(as_of, now=before_cutoff) == "2026-12-05T22:30:00Z"


def test_refresh_theme_momentum_refreshes_default_path_and_skips_custom(tmp_path: Path) -> None:
    repo = tmp_path / "rscp"
    (repo / "src").mkdir(parents=True)
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir(parents=True)
    builder = scripts_dir / "build_theme_momentum_snapshot.py"
    builder.write_text(
        "\n".join(
            [
                "import argparse, json",
                "from pathlib import Path",
                "p = argparse.ArgumentParser()",
                "p.add_argument('--as-of')",
                "p.add_argument('--generated-at')",
                "p.add_argument('--output')",
                "a = p.parse_args()",
                "Path(a.output).write_text(json.dumps({'as_of': a.as_of, 'generated_at': a.generated_at}), encoding='utf-8')",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    ok_custom, detail_custom = refresh.refresh_theme_momentum(
        signal_repo=repo,
        theme_rel="custom/theme.json",
        as_of=dt.date(2026, 12, 5),
        python_executable=sys.executable,
    )
    assert ok_custom is False
    assert detail_custom == "skipped_custom_path"

    ok, detail = refresh.refresh_theme_momentum(
        signal_repo=repo,
        theme_rel=refresh.DEFAULT_THEME_REL,
        as_of=dt.date(2026, 12, 5),
        now=dt.datetime(2026, 12, 6, 13, 0, tzinfo=dt.UTC),
        python_executable=sys.executable,
    )
    assert ok is True
    assert detail == "refreshed_as_of_2026-12-05"
    written = json.loads((repo / refresh.DEFAULT_THEME_REL).read_text(encoding="utf-8"))
    assert written == {"as_of": "2026-12-05", "generated_at": "2026-12-06T00:00:00Z"}


def test_refresh_political_events_preserves_existing_file_on_failure(tmp_path: Path) -> None:
    repo = tmp_path / "petr"
    (repo / "src").mkdir(parents=True)
    (repo / "config").mkdir(parents=True)
    (repo / "scripts").mkdir(parents=True)
    (repo / "data" / "live").mkdir(parents=True)
    (repo / "config" / "core_us_equity_aliases.csv").write_text("symbol,name,aliases\nNVDA,NVIDIA,NVDA\n", encoding="utf-8")
    (repo / "scripts" / "fetch_rss_sources.py").write_text("import sys; sys.exit(2)\n", encoding="utf-8")
    (repo / "scripts" / "extract_source_mentions.py").write_text("import sys; sys.exit(0)\n", encoding="utf-8")
    existing = repo / refresh.DEFAULT_POLITICAL_REL
    existing.write_text("event_id,symbol\nkeep-1,NVDA\n", encoding="utf-8")

    ok, detail = refresh.refresh_political_events(
        political_repo=repo,
        events_rel=refresh.DEFAULT_POLITICAL_REL,
        python_executable=sys.executable,
    )
    assert ok is False
    assert detail == "rss_fetch_failed_rc_2"
    assert existing.read_text(encoding="utf-8") == "event_id,symbol\nkeep-1,NVDA\n"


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
