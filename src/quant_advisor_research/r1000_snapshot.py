"""Optional reader for the Russell 1000 multi-factor feature snapshot (UsEquitySnapshotPipelines).

The producer publishes only to a private bucket and to GitHub Actions artifacts, and neither is
readable without credentials, so scheduled QAR runs use the curated fallback pool and compute
the same feature set from public prices. If an operator exposes the snapshot at a public https
URL or a local path (``QAR_R1000_SNAPSHOT``), it is used as the pool and quant base.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

SNAPSHOT_COLUMNS = (
    "as_of", "symbol", "sector", "close", "volume", "adv20_usd", "history_days",
    "mom_6_1", "mom_12_1", "sma200_gap", "vol_63", "maxdd_126", "eligible",
)
NUMERIC = ("close", "volume", "adv20_usd", "history_days", "mom_6_1", "mom_12_1", "sma200_gap", "vol_63", "maxdd_126")
MAX_AGE_DAYS = 45
MAX_BYTES = 20 * 1024 * 1024


def _fetch(source: str) -> bytes:
    if source.startswith("https://"):
        request = urllib.request.Request(source, headers={"User-Agent": "QuantAdvisorResearch/1.0"})
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - operator-supplied https URL.
            return response.read(MAX_BYTES + 1)
    return Path(source).read_bytes()


def _number(value: str) -> float | None:
    try:
        return float(value) if value not in ("", "nan", "NaN") else None
    except ValueError:
        return None


def parse_snapshot(payload: bytes, *, as_of: dt.date) -> tuple[dict[str, dict[str, Any]], str]:
    """Return (rows by symbol, reason). An empty dict means the snapshot is unusable."""

    if len(payload) > MAX_BYTES:
        return {}, "snapshot_too_large"
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8", errors="replace")))
    if not set(SNAPSHOT_COLUMNS) <= set(reader.fieldnames or ()):
        return {}, "snapshot_missing_columns"
    rows: dict[str, dict[str, Any]] = {}
    snapshot_dates: set[str] = set()
    for raw in reader:
        row: dict[str, Any] = {"sector": raw["sector"], "eligible": raw["eligible"].strip().lower() == "true"}
        row.update({name: _number(raw[name]) for name in NUMERIC})
        rows[raw["symbol"].strip().upper()] = row
        snapshot_dates.add(raw["as_of"][:10])
    if not rows or len(snapshot_dates) != 1:
        return {}, "snapshot_empty_or_mixed_dates"
    snapshot_date = dt.date.fromisoformat(next(iter(snapshot_dates)))
    if snapshot_date > as_of or (as_of - snapshot_date).days > MAX_AGE_DAYS:
        return {}, "snapshot_stale_or_future"
    return rows, f"snapshot_as_of_{snapshot_date.isoformat()}"


def load_snapshot(
    source: str | None, *, as_of: dt.date, fetcher: Callable[[str], bytes] = _fetch
) -> tuple[dict[str, dict[str, Any]], str]:
    if not source:
        return {}, "not_configured"
    try:
        return parse_snapshot(fetcher(source), as_of=as_of)
    except (OSError, ValueError, UnicodeError) as exc:
        return {}, f"snapshot_unreadable:{type(exc).__name__}"
