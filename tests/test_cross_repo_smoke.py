"""Regression test for deterministic offline standalone advisory smoke."""

from __future__ import annotations

from pathlib import Path

from quant_advisor_research.cross_repo_smoke import run_cross_repo_smoke


def test_standalone_smoke_succeeds_offline_with_seeded_cache(tmp_path: Path) -> None:
    summary = run_cross_repo_smoke(as_of="2026-12-18", work_dir=tmp_path / "smoke")
    assert summary["as_of"] == "2026-12-18"
    assert Path(summary["report"]).is_file()
    assert (Path(summary["site"]) / "index.html").is_file()
    assert (Path(summary["site"]) / "feed.xml").is_file()
