"""Which inputs an issue had, and which of them had a problem.

An input that was never part of the run (``not_provided``) is not a fault: it is left out of
the source tables and out of every "missing or stale" count.
"""

from __future__ import annotations

import html
from typing import Any

from ._html_parts import (
    _STATUS_BADGES,
    _format_utc_minute,
    _not_recorded,
    _parse_date,
    _status_badge,
    _status_badge_for,
    _t,
    _tip,
)

NOT_PROVIDED = "not_provided"
PROBLEM_STATUSES = frozenset({"missing", "invalid", "stale"})

_CHECK_NAME_PAIRS = {
    "political_events": "Political events",
    "political_watchlist": "Political watchlist",
    "ai_signal": "AI research signal",
    "theme_momentum": "Theme momentum snapshot",
    "market_confirmation": "Market confirmation",
}

_PROVENANCE_RANK = {"ok": 0, "unknown": 1, "stale": 2, "failed": 3}
_PROVENANCE_WINDOW_DAYS = 40


def _checks(report: dict[str, Any]) -> list[dict[str, Any]]:
    checks = report.get("input_checks")
    return [item for item in checks if isinstance(item, dict)] if isinstance(checks, list) else []


def _is_not_provided(item: dict[str, Any]) -> bool:
    return item.get("status") == "missing" and item.get("detail") == NOT_PROVIDED


def supplied_checks(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Recorded checks without the inputs that were not part of this run."""
    return [item for item in _checks(report) if not _is_not_provided(item)]


def input_gap_counts(report: dict[str, Any]) -> tuple[int, int]:
    """(inputs with a problem, inputs that were part of the run)."""
    items = supplied_checks(report)
    return sum(item.get("status") in PROBLEM_STATUSES for item in items), len(items)


def input_rows(report: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """(label, status, is_problem) for the data notes of a research issue."""
    rows = []
    for item in supplied_checks(report):
        status = str(item.get("status", "unknown"))
        # An unknown check name may be an internal identifier and is never echoed.
        label = _CHECK_NAME_PAIRS.get(str(item.get("name")), "Other input")
        value = _STATUS_BADGES.get(status, _STATUS_BADGES["unknown"])[1]
        rows.append((label, value, status in PROBLEM_STATUSES))
    return rows


def _is_old(report: dict[str, Any], *dates: Any) -> bool:
    """Whether the first readable date is outside the freshness window of the report."""
    checked = next((day for value in dates if (day := _parse_date(value))), None)
    report_day = _parse_date(report.get("as_of"))
    return bool(checked and report_day and (report_day - checked).days > _PROVENANCE_WINDOW_DAYS)


def _freshness_state(report: dict[str, Any], entry: dict[str, Any]) -> str:
    reason = str(entry.get("reason") or "")
    if entry.get("present") is False or entry.get("valid") is False:
        return "stale" if reason in {"expired", "stale", "stale_as_of"} else "failed"
    if reason and reason not in {"fresh", "legacy_expiry_compatibility"}:
        return "stale" if "stale" in reason or "expired" in reason else "failed"
    return "stale" if _is_old(report, entry.get("as_of"), entry.get("generated_at")) else "ok"


def _check_state(report: dict[str, Any], item: dict[str, Any]) -> str:
    status = str(item.get("status") or "unknown")
    if status in {"missing", "invalid"}:
        return "failed"
    if status == "stale" or (status == "available" and _is_old(report, item.get("as_of"))):
        return "stale"
    return "unknown" if status in {"unknown", "unverified"} else "ok"


def _provenance_state(report: dict[str, Any], name: str) -> str:
    """Worst recorded state for one source; never invent an unrecorded status."""
    freshness = report.get("freshness")
    entry = freshness.get(name) if isinstance(freshness, dict) else None
    states = [_freshness_state(report, entry)] if isinstance(entry, dict) else []
    states.extend(_check_state(report, item) for item in _checks(report) if item.get("name") == name)
    return max(states, key=lambda state: _PROVENANCE_RANK[state], default="ok")


def _provenance_names(report: dict[str, Any]) -> list[str]:
    names: list[str] = []
    freshness = report.get("freshness")
    if isinstance(freshness, dict):
        # Freshness keys are declared upstream sources; show an unlabelled one
        # under its own key rather than hiding it from the strip.
        names.extend(
            str(name) for name, entry in freshness.items()
            if not (isinstance(entry, dict) and entry.get("reason") == NOT_PROVIDED)
        )
    # Unknown check names may be internal resource identifiers, so only
    # display the ones with a public label.
    names.extend(
        str(item.get("name")) for item in supplied_checks(report) if str(item.get("name")) in _CHECK_NAME_PAIRS
    )
    return list(dict.fromkeys(names))


def _provenance_strip(report: dict[str, Any]) -> str:
    """Render recorded freshness only; an absent source field shows nothing."""
    names = _provenance_names(report)
    if not names:
        return ""

    items = []
    for name in names:
        state = _provenance_state(report, name)
        en = _CHECK_NAME_PAIRS.get(name, name)
        items.append(
            f'<li class="prov-item prov-{state} is-{state}" data-state="{state}">'
            f'<span class="prov-dot" aria-hidden="true"></span>'
            f'<span class="prov-label">{_t(en)}</span></li>'
        )
    checked = _format_utc_minute(report.get("generated_at"))
    check_tip = ""
    if checked:
        check_tip = _tip(
            "Check time",
            _t("Report generated at ")
            + f'<span class="num">{html.escape(checked)}</span>',
            extra_class="prov-check",
        )
    return (
        '<div class="provenance" role="note" aria-label="Data freshness">'
        '<div class="wrap">'
        '<span class="prov-window">'
        f'{_t(f"{_PROVENANCE_WINDOW_DAYS}-day data freshness")}</span>'
        f'<ul class="prov-list">{"".join(items)}</ul>'
        f"{check_tip}"
        "</div></div>"
    )


def _recorded_input_blockers(report: dict[str, Any]) -> str:
    """Expose known archive warnings without inventing missing input checks."""
    warnings = report.get("summary", {}).get("data_quality_warnings")
    if not isinstance(warnings, list):
        return ""
    messages = {
        "ai_signal_provenance_untrusted": "AI signal provenance was not trusted; it cannot support this report's conclusions.",
        "theme_momentum_stale_as_of": "Theme momentum predates the report freshness window; it cannot support this report's conclusions.",
    }
    # Only fixed, known messages are public. Unknown diagnostics can contain
    # private source details and must never be echoed from an archived payload.
    items = "".join(f"<li>{_t(message)}</li>" for code, message in messages.items() if code in warnings)
    if not items:
        return ""
    return (
        f'<ul>{items}</ul><p class="small muted">'
        + _t("These recorded blockers do not establish complete input checks; unrecorded states remain unknown.")
        + "</p>"
    )


def _check_summary(report: dict[str, Any]) -> str:
    if not isinstance(report.get("input_checks"), list):
        return (
            '<p class="small muted">'
            + _t("Input status not recorded (legacy report format); this does not mean inputs were complete.")
            + "</p>"
            + _recorded_input_blockers(report)
        )
    counts: dict[str, int] = {}
    for item in supplied_checks(report):
        status = str(item.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    chips = " ".join(
        _status_badge(_STATUS_BADGES[status][0], f"{_STATUS_BADGES[status][1]} {counts[status]}")
        for status in ("available", "stale", "missing", "invalid", "unknown")
        if status in counts
    )
    if not chips:
        chips = _t("No input checks declared")
    return f'<div class="small muted">{_t("Input checks")}</div><div class="check-summary">{chips}</div>'

def _row_state_class(status: Any) -> str:
    text = str(status or "unknown")
    if text == "stale":
        return "row-stale"
    if text in {"missing", "invalid"}:
        return "row-excluded"
    if text in {"unknown", "unverified"}:
        return "row-unknown"
    return ""


def _check_row(item: dict[str, Any]) -> str:
    name = str(item.get("name", ""))
    known_name = _CHECK_NAME_PAIRS.get(name)
    # Unknown check names may be internal resource identifiers.  Show a
    # generic label and never echo the raw value in public HTML.
    code_html = f" <code>{html.escape(name)}</code>" if known_name else ""
    status = str(item.get("status", "unknown"))
    as_of = html.escape(str(item.get("as_of") or ""), quote=True)
    date_html = f'<time datetime="{as_of}">{as_of}</time>' if as_of else _not_recorded()
    row_class = _row_state_class(status)
    row_attr = f' class="{row_class}"' if row_class else ""
    return (
        f'<tr{row_attr}><th scope="row" data-h="Input"><span>{_t(known_name or "Other inputs")}</span>'
        f"{code_html}</th>"
        f'<td class="status-cell" data-h="Status">{_status_badge_for(status)}</td>'
        f'<td class="num" data-h="Data as of">{date_html}</td>'
        f'<td data-h="Detail (source code)"><code>{html.escape(str(item.get("detail", "")))}</code></td></tr>'
    )


def _not_provided_note(report: dict[str, Any]) -> str:
    """One neutral line, so that a reader still learns what this issue did not use."""
    names = [
        _CHECK_NAME_PAIRS.get(str(item.get("name")), "Other inputs")
        for item in _checks(report) if _is_not_provided(item)
    ]
    if not names:
        return ""
    text = f"Not part of this run: {', '.join(dict.fromkeys(names))}."
    return f'<p class="legend small muted">{_t(text)}</p>'


def _input_checks_section(report: dict[str, Any], *, open_evidence: bool) -> str:
    if not isinstance(report.get("input_checks"), list):
        blockers = _recorded_input_blockers(report)
        if not blockers:
            return ""
        return (
            '<section class="panel section" id="inputs" aria-labelledby="inputs-h">'
            f'<div class="panel-head"><h2 id="inputs-h">{_t("Input status")}</h2></div>'
            f'<div class="panel-body">{blockers}</div></section>'
        )
    rows = "".join(_check_row(item) for item in supplied_checks(report))
    if rows:
        table = (
            '<table class="stack evidence-table"><thead><tr>'
            f'<th scope="col">{_t("Input")}</th><th scope="col">{_t("Status")}</th>'
            f'<th scope="col" class="num">{_t("Data as of")}</th>'
            f'<th scope="col">{_t("Detail")}</th>'
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )
    else:
        text = "No input was part of this run." if _checks(report) else "No input checks were declared."
        table = f'<div class="panel-body muted">{_t(text)}</div>'
    return f"""
    <details class="panel evidence section" id="inputs"{" open" if open_evidence else ""}>
      <summary><span class="panel-title" id="inputs-h">{_t("Input status")}</span>
        <span class="aside">{_t("Evidence table")}</span></summary>
      {table}
      {_not_provided_note(report)}
      <div class="legend small muted">{_t("“Available” for CSV inputs means parsed, not freshness-verified. Unrecorded dates are never replaced with the report date.")}</div>
    </details>
    """
