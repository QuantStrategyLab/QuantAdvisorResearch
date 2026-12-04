#!/usr/bin/env python3
"""Best-effort in-flight refresh of upstream research context artifacts.

Runs strictly under read-only repository permissions (no Git writes or cross-repo
tokens required). When workflows use the default checked-out upstream paths, this
script refreshes point-in-time theme momentum snapshots and public political RSS
events in place inside the runner workspace so downstream advisory builds do not
starve when upstream repos run in artifact-only mode.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quant_advisor_research.time_contract import canonical_reference_time  # noqa: E402


DEFAULT_THEME_REL = "data/output/theme_momentum_snapshot.json"
DEFAULT_POLITICAL_REL = "data/live/political_events.csv"
PROXY_ENV_VARS = (
    "MARKET_DATA_PROXY_URLS",
    "HTTPS_PROXY",
    "HTTP_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
)


def target_snapshot_generated_at(as_of: dt.date, *, now: dt.datetime | None = None) -> str:
    """Return a non-future UTC timestamp bounded by the closed period's reference time."""
    current = (now or dt.datetime.now(dt.UTC)).astimezone(dt.UTC)
    cutoff = canonical_reference_time(as_of)
    return min(current, cutoff).isoformat().replace("+00:00", "Z")


def _with_pythonpath(src_dir: Path) -> dict[str, str]:
    env = dict(os.environ)
    for name in PROXY_ENV_VARS:
        value = os.environ.get(name)
        if value is not None:
            env[name] = value
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{existing}" if existing else str(src_dir)
    return env


def refresh_theme_momentum(
    *,
    signal_repo: Path,
    theme_rel: str,
    as_of: dt.date,
    now: dt.datetime | None = None,
    python_executable: str = sys.executable,
    theme_output_path: str | Path | None = None,
) -> tuple[bool, str]:
    if not theme_rel or Path(theme_rel).as_posix() != DEFAULT_THEME_REL:
        return False, "skipped_custom_path"
    signal_repo = Path(signal_repo).resolve()
    script = signal_repo / "scripts" / "build_theme_momentum_snapshot.py"
    if not script.is_file():
        return False, "builder_script_missing"

    destination = Path(theme_output_path).resolve() if theme_output_path is not None else signal_repo / theme_rel
    generated_at = target_snapshot_generated_at(as_of, now=now)
    with tempfile.TemporaryDirectory(prefix="qar-theme-refresh-") as temp_dir:
        staged = Path(temp_dir) / "theme_momentum_snapshot.json"
        cmd = [
            python_executable,
            str(script),
            "--as-of",
            as_of.isoformat(),
            "--generated-at",
            generated_at,
            "--output",
            str(staged),
        ]
        result = subprocess.run(
            cmd,
            cwd=signal_repo,
            env=_with_pythonpath(signal_repo / "src"),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0 and "unrecognized arguments: --generated-at" in (result.stderr or ""):
            # Compatibility fallback if upstream main has not merged --generated-at yet.
            cmd_legacy = [
                python_executable,
                str(script),
                "--as-of",
                as_of.isoformat(),
                "--output",
                str(staged),
            ]
            result = subprocess.run(
                cmd_legacy,
                cwd=signal_repo,
                env=_with_pythonpath(signal_repo / "src"),
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0 and staged.is_file():
                payload = json.loads(staged.read_text(encoding="utf-8"))
                payload["generated_at"] = generated_at
                staged.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        if result.returncode != 0 or not staged.is_file():
            return False, f"builder_failed_rc_{result.returncode}"
        try:
            payload = json.loads(staged.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False, "invalid_json_output"
        if not isinstance(payload, dict) or not payload.get("as_of"):
            return False, "incomplete_snapshot"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged, destination)
    return True, f"refreshed_as_of_{payload['as_of']}"


def refresh_political_events(
    *,
    political_repo: Path,
    events_rel: str,
    python_executable: str = sys.executable,
) -> tuple[bool, str]:
    if not events_rel or Path(events_rel).as_posix() != DEFAULT_POLITICAL_REL:
        return False, "skipped_custom_path"
    fetch_script = political_repo / "scripts" / "fetch_rss_sources.py"
    extract_script = political_repo / "scripts" / "extract_source_mentions.py"
    aliases = political_repo / "config" / "core_us_equity_aliases.csv"
    if not (fetch_script.is_file() and extract_script.is_file() and aliases.is_file()):
        return False, "pipeline_scripts_missing"

    destination = political_repo / events_rel
    env = _with_pythonpath(political_repo / "src")
    with tempfile.TemporaryDirectory(prefix="qar-political-refresh-") as temp_dir:
        temp_path = Path(temp_dir)
        items_csv = temp_path / "source_items.csv"
        status_json = temp_path / "source_fetch_status.json"
        events_csv = temp_path / "political_events.csv"

        fetch_run = subprocess.run(
            [
                python_executable,
                str(fetch_script),
                "--output",
                str(items_csv),
                "--status-output",
                str(status_json),
            ],
            cwd=political_repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if fetch_run.returncode != 0 or not items_csv.is_file():
            return False, f"rss_fetch_failed_rc_{fetch_run.returncode}"

        extract_run = subprocess.run(
            [
                python_executable,
                str(extract_script),
                "--raw-items",
                str(items_csv),
                "--aliases",
                str(aliases),
                "--output",
                str(events_csv),
            ],
            cwd=political_repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if extract_run.returncode != 0 or not events_csv.is_file():
            return False, f"mention_extract_failed_rc_{extract_run.returncode}"

        with events_csv.open(newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
        if "event_id" not in header or "symbol" not in header:
            return False, "invalid_events_csv_header"

        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(events_csv, destination)
    return True, "refreshed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Best-effort in-flight refresh of upstream advisory context.")
    parser.add_argument("--as-of", required=True, help="Report as_of date (YYYY-MM-DD)")
    parser.add_argument("--signal-repo", default="../research-signal-context", help="Checked-out RSCP repo path")
    parser.add_argument("--theme-momentum-rel", default=DEFAULT_THEME_REL, help="Theme momentum path inside signal repo")
    parser.add_argument("--political-repo", default="../political-events", help="Checked-out political events repo path")
    parser.add_argument("--political-events-rel", default=DEFAULT_POLITICAL_REL, help="Events CSV path inside political repo")
    parser.add_argument(
        "--theme-output-path",
        default=None,
        help="Optional isolated output path for theme_momentum_snapshot.json (default: inside signal repo)",
    )
    args = parser.parse_args(argv)

    as_of = dt.date.fromisoformat(args.as_of.strip())
    theme_ok, theme_detail = refresh_theme_momentum(
        signal_repo=Path(args.signal_repo),
        theme_rel=args.theme_momentum_rel,
        as_of=as_of,
        theme_output_path=Path(args.theme_output_path) if args.theme_output_path else None,
    )
    political_ok, political_detail = refresh_political_events(
        political_repo=Path(args.political_repo),
        events_rel=args.political_events_rel,
    )
    summary = {
        "as_of": as_of.isoformat(),
        "theme_momentum": {"refreshed": theme_ok, "detail": theme_detail},
        "political_events": {"refreshed": political_ok, "detail": political_detail},
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
