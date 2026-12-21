from __future__ import annotations

import datetime as dt
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ._site_css import (
    ARCHIVE_PAGE_CSS,
    DESK_CSS,
    INDEX_PAGE_CSS,
    REPORT_PAGE_CSS,
    SITE_BASE_CSS,
    SITE_MEDIA_CSS,
)
from .advisory_report import display_number, display_percent, sector_label, theme_label
from .recommendation_reason import (
    all_scores_below_threshold,
    final_decisions_recorded,
    format_empty_recommendation_line,
    has_final_recommendations,
    inputs_verified,
    ranking_evidence_complete,
    threshold_unmet,
)
from .research_desk import (
    data_rows,
    format_day,
    format_minute,
    number_word,
    render_desk_lead,
    render_desk_sections,
    render_method_notes,
)
from .research_render import has_research_sections
from .research_sections import DISCLAIMER
from .time_contract import is_report_expired

HORIZON_COLUMNS = (
    ("long", "Long", "1-3 years"),
    ("medium", "Medium", "2-12 weeks"),
    ("short", "Short", "1-10 trading days"),
)
INDEX_HISTORY_LIMIT = 5
RSS_ITEM_LIMIT = 20
TREND_WINDOW = 12
TREND_MIN_POINTS = 3
SPARKLINE_WIDTH = 120.0
SPARKLINE_HEIGHT = 40.0

SITE_ICON_FILENAME = "favicon.svg"
SITE_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="4" y="4" width="56" height="56" rx="12" fill="#172033"/>
  <rect x="15" y="17" width="34" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="29" width="24" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="41" width="14" height="7" rx="1.5" fill="#4fb3a7"/>
</svg>
"""


SITE_ASSET_DIR = Path(__file__).with_name("site_assets")


def write_site_assets(output: Path) -> list[Path]:
    """Write the icon, the self-hosted fonts and their licences next to the pages."""
    icon = output / SITE_ICON_FILENAME
    icon.write_text(SITE_ICON_SVG, encoding="utf-8")
    written = [icon]
    for source in sorted(SITE_ASSET_DIR.iterdir()):
        target = output / source.name
        target.write_bytes(source.read_bytes())
        written.append(target)
    return written


def slug(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return text or "report"


def format_datetime(value: str) -> str:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = dt.datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.astimezone(dt.UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")


def report_filename(report: dict[str, Any]) -> str:
    return f"{report['as_of']}-{slug(report['cadence'])}-model-recommendations.html"


def cadence_label(report: dict[str, Any]) -> str:
    cadence = str(report.get("cadence", ""))
    return CADENCE_LABELS_EN.get(cadence, cadence.title())


def format_theme_ids(theme_ids: Any) -> str:
    if isinstance(theme_ids, str):
        theme_ids = [theme_ids]
    if not isinstance(theme_ids, list):
        theme_ids = []
    return ", ".join(theme_label(theme_id) for theme_id in theme_ids) or "None"


def format_candidate_theme_ids(candidate: dict[str, Any]) -> str:
    theme_name_by_id = {
        str(theme.get("theme_id", "")): str(theme.get("theme_name", ""))
        for theme in candidate.get("themes", [])
        if isinstance(theme, dict)
    }
    labels = [
        theme_label(theme_id, theme_name_by_id.get(str(theme_id), ""))
        for theme_id in candidate.get("theme_ids", [])
    ]
    return ", ".join(labels) or "None"


METHOD_DOC_URL = (
    "https://github.com/QuantStrategyLab/QuantAdvisorResearch/blob/main/docs/system-design.md"
)
MAIN_SITE_URL = "/"

CADENCE_LABELS_EN = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}

_HORIZON_LABELS = {
    "long": ("Long", "1–3 years"),
    "medium": ("Medium", "2–12 weeks"),
    "short": ("Short", "1–10 trading days"),
}

_CHECK_NAME_PAIRS = {
    "political_events": "Political events",
    "political_watchlist": "Political watchlist",
    "ai_signal": "AI research signal",
    "theme_momentum": "Theme momentum snapshot",
    "market_confirmation": "Market confirmation",
}

_STATUS_BADGES = {
    "available": ("b-ok", "Available"),
    "missing": ("b-bad", "Missing"),
    "stale": ("b-warn", "Stale"),
    "invalid": ("b-bad", "Invalid / unavailable"),
    "unknown": ("b-unk", "Unknown"),
    "unverified": ("b-info", "Unverified"),
}

_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

SITE_SCRIPT_JS = """
(function () {
  var root = document.documentElement;
  function store(k, v) {
    try {
      if (v === undefined) return localStorage.getItem(k);
      localStorage.setItem(k, v);
    } catch (e) { return null; }
  }
  var theme = store("qar.theme") || "auto";
  if (["auto", "light", "dark"].indexOf(theme) < 0) theme = "auto";

  var order = ["auto", "light", "dark"];
  function apply() {
    var next = order[(order.indexOf(theme) + 1) % order.length];
    root.setAttribute("data-theme", theme);
    document.querySelectorAll(".theme-toggle").forEach(function (b) {
      b.hidden = false;
      b.setAttribute("aria-label", "Colour theme: " + theme + ". Switch to " + next + ".");
      b.title = "Colour theme: " + theme;
    });
  }
  document.addEventListener("click", function (ev) {
    if (!ev.target.closest(".theme-toggle")) return;
    theme = order[(order.indexOf(theme) + 1) % order.length];
    store("qar.theme", theme);
    apply();
  });
  apply();

  /* Stock cases are readable without scripting; here each one folds under its row. */
  document.querySelectorAll(".stocks button[aria-controls]").forEach(function (b) {
    var row = document.getElementById(b.getAttribute("aria-controls"));
    if (!row) return;
    function show(open) {
      row.hidden = !open;
      b.setAttribute("aria-expanded", String(open));
    }
    show(false);
    b.addEventListener("click", function () { show(row.hidden); });
  });

  /* Tips open on hover/focus in CSS; a tap toggles the same state here. */
  document.addEventListener("click", function (ev) {
    var tip = ev.target.closest(".tip");
    document.querySelectorAll(".tip[data-open]").forEach(function (openTip) {
      if (openTip !== tip) {
        openTip.removeAttribute("data-open");
        openTip.setAttribute("aria-expanded", "false");
      }
    });
    if (!tip) return;
    var open = tip.hasAttribute("data-open");
    if (open) { tip.removeAttribute("data-open"); } else { tip.setAttribute("data-open", ""); }
    tip.setAttribute("aria-expanded", open ? "false" : "true");
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      document.querySelectorAll(".tip[data-open]").forEach(function (tip) {
        tip.removeAttribute("data-open");
        tip.setAttribute("aria-expanded", "false");
      });
      return;
    }
    if (ev.key !== "Enter" && ev.key !== " ") return;
    var focused = document.activeElement;
    if (!focused || !focused.classList || !focused.classList.contains("tip")) return;
    ev.preventDefault();
    var open = focused.hasAttribute("data-open");
    if (open) { focused.removeAttribute("data-open"); } else { focused.setAttribute("data-open", ""); }
    focused.setAttribute("aria-expanded", open ? "false" : "true");
  });

  /* The static text always states the expiry instant; JS only adds the state. */
  function updateExpiry() {
    var now = Date.now();
    document.querySelectorAll("[data-expires]").forEach(function (el) {
      var exp = Date.parse(el.getAttribute("data-expires"));
      if (isNaN(exp)) return;
      var expired = now > exp;
      document.querySelectorAll("[data-when-expired]").forEach(function (n) { n.hidden = !expired; });
      document.querySelectorAll("[data-when-current]").forEach(function (n) { n.hidden = expired; });
    });
  }
  updateExpiry();
  window.setInterval(updateExpiry, 1000);
  document.addEventListener("visibilitychange", updateExpiry);
})();
"""

_PAGE_CSS = {
    "latest": INDEX_PAGE_CSS + DESK_CSS,
    "archive": ARCHIVE_PAGE_CSS,
    "": REPORT_PAGE_CSS + DESK_CSS,
}


def _t(text: Any) -> str:
    """UI string, HTML-escaped here and never by callers."""
    return html.escape(str(text))


def _not_recorded(en: str = "Not recorded") -> str:
    return f'<span class="none">{_t(en)}</span>'


def _tip(
    label_en: str,
    body_html: str,
    *,
    extra_class: str = "",
) -> str:
    """A quiet inline label whose note appears on hover, focus or tap."""
    css = "tip" + (f" {extra_class}" if extra_class else "")
    tip_id = f"tip-{slug(label_en)}"
    return (
        f'<span class="{css}" tabindex="0" role="button" aria-expanded="false" aria-describedby="{tip_id}">'
        f'<span class="tip-label">{_t(label_en)}</span>'
        f'<span class="tip-body" id="{tip_id}" role="tooltip">{body_html}</span>'
        "</span>"
    )


def _parse_date(value: Any) -> dt.date | None:
    text = str(value or "").strip()
    if len(text) < 10:
        return None
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


_PROVENANCE_LABELS = {
    "political_events": "Political events",
    "political_watchlist": "Political watchlist",
    "ai_signal": "AI research signal",
    "theme_momentum": "Theme momentum snapshot",
    "market_confirmation": "Market confirmation",
}
_PROVENANCE_RANK = {"ok": 0, "unknown": 1, "stale": 2, "failed": 3}
_PROVENANCE_WINDOW_DAYS = 40


def _provenance_state(report: dict[str, Any], name: str) -> str:
    """Worst recorded state for one source; never invent an unrecorded status."""
    state = "ok"
    freshness = report.get("freshness")
    entry = freshness.get(name) if isinstance(freshness, dict) else None
    if isinstance(entry, dict):
        reason = str(entry.get("reason") or "")
        if entry.get("present") is False or entry.get("valid") is False:
            state = "stale" if reason in {"expired", "stale", "stale_as_of"} else "failed"
        elif reason and reason not in {"fresh", "legacy_expiry_compatibility"}:
            state = "stale" if "stale" in reason or "expired" in reason else "failed"
        else:
            checked = _parse_date(entry.get("as_of")) or _parse_date(entry.get("generated_at"))
            report_day = _parse_date(report.get("as_of"))
            if checked and report_day and (report_day - checked).days > _PROVENANCE_WINDOW_DAYS:
                state = "stale"

    checks = report.get("input_checks")
    if isinstance(checks, list):
        for item in checks:
            if not isinstance(item, dict) or item.get("name") != name:
                continue
            status = str(item.get("status") or "unknown")
            if status in {"missing", "invalid"}:
                state = "failed" if _PROVENANCE_RANK["failed"] > _PROVENANCE_RANK[state] else state
            elif status == "stale":
                state = "stale" if _PROVENANCE_RANK["stale"] > _PROVENANCE_RANK[state] else state
            elif status in {"unknown", "unverified"} and state == "ok":
                state = "unknown"
            checked = _parse_date(item.get("as_of"))
            report_day = _parse_date(report.get("as_of"))
            if (
                status == "available"
                and checked
                and report_day
                and (report_day - checked).days > _PROVENANCE_WINDOW_DAYS
            ):
                state = "stale" if _PROVENANCE_RANK["stale"] > _PROVENANCE_RANK[state] else state
    return state


def _provenance_strip(report: dict[str, Any]) -> str:
    """Render recorded freshness only; an absent source field shows nothing."""
    names: list[str] = []
    freshness = report.get("freshness")
    if isinstance(freshness, dict):
        # Freshness keys are declared upstream sources; show an unlabelled one
        # under its own key rather than hiding it from the strip.
        names.extend(str(name) for name in freshness)
    checks = report.get("input_checks")
    if isinstance(checks, list):
        # Unknown check names may be internal resource identifiers, so only
        # display the ones with a public label.
        names.extend(
            str(item.get("name"))
            for item in checks
            if isinstance(item, dict)
            and str(item.get("name")) in _PROVENANCE_LABELS
        )
    names = list(dict.fromkeys(names))
    if not names:
        return ""

    items = []
    for name in names:
        state = _provenance_state(report, name)
        en = _PROVENANCE_LABELS.get(name, name)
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


def _cadence_html(report: dict[str, Any]) -> str:
    cadence = str(report.get("cadence", ""))
    return _t(CADENCE_LABELS_EN.get(cadence, cadence.title()))


_ISSUE_MONTHS_EN = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

# How one step between issues is named in the trend end labels.
_TREND_PERIODS = {
    "daily": ("day", "days"),
    "weekly": ("week", "weeks"),
    "monthly": ("month", "months"),
}


def _issue_date_text(value: Any) -> str:
    """Recorded report date in the masthead's format."""
    day = _parse_date(value)
    if day is None:
        return str(value or "").strip()
    return f"{_ISSUE_MONTHS_EN[day.month - 1]} {day.day}, {day.year}"


def issue_number(report: dict[str, Any], reports: list[dict[str, Any]] | None = None) -> int | None:
    """1-based position among published reports of the same cadence, oldest first.

    Returns None when the caller has no full report list or the report is not in
    it: a missing number is never guessed.
    """
    if not reports:
        return None
    cadence = str(report.get("cadence", ""))
    as_of = str(report.get("as_of", ""))
    same_cadence = [
        item
        for item in reports
        if isinstance(item, dict) and str(item.get("cadence", "")) == cadence
    ]
    same_cadence.sort(key=lambda item: str(item.get("as_of", "")))
    for position, item in enumerate(same_cadence, start=1):
        if item is report or (as_of and str(item.get("as_of", "")) == as_of):
            return position
    return None


def render_issue_masthead(report: dict[str, Any], *, reports: list[dict[str, Any]] | None = None) -> str:
    """Issue line at the top of a report page or the index lead.

    Without the full published list only cadence and date are shown.
    """
    number = issue_number(report, reports)
    cadence = str(report.get("cadence", ""))
    cadence_en = CADENCE_LABELS_EN.get(cadence, cadence.title())
    parts = [f"Issue {number}"] if number else []
    parts.extend(part for part in (cadence_en, _issue_date_text(report.get("as_of"))) if part)
    if not parts:
        return ""
    return f'<p class="issue-line">{html.escape(" · ".join(parts))}</p>'


def _issue_block(report: dict[str, Any], *, reports: list[dict[str, Any]] | None = None) -> str:
    """Nameplate text: which issue this is and until when it stands."""
    expires = str(report.get("expires_at") or "").strip()
    if not expires:
        return render_issue_masthead(report, reports=reports) + "<p>Expiry not recorded</p>"
    # The script reads the expiry from this marker, so every page about one issue must carry it.
    marker = f'<span data-expires="{html.escape(expires, quote=True)}"></span>'
    return f"{render_issue_masthead(report, reports=reports)}<p>Valid until {_t(format_minute(expires))}{marker}</p>"


def _trend_history(
    report: dict[str, Any], reports: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Up to TREND_WINDOW same-cadence reports ending with this report."""
    if not reports:
        return []
    cadence = str(report.get("cadence", ""))
    as_of = str(report.get("as_of", ""))
    keyed: dict[str, dict[str, Any]] = {}
    for item in reports:
        if not isinstance(item, dict) or str(item.get("cadence", "")) != cadence:
            continue
        item_as_of = str(item.get("as_of", ""))
        if as_of and item_as_of and item_as_of > as_of:
            continue
        keyed[item_as_of] = item
    # The page being rendered supplies its own point, not a stale copy.
    keyed.pop(as_of, None)
    keyed[as_of] = report
    ordered = sorted(keyed.values(), key=lambda item: str(item.get("as_of", "")))
    return ordered[-TREND_WINDOW:]


def _trend_scores(
    report: dict[str, Any], reports: list[dict[str, Any]] | None, horizon: str
) -> list[float]:
    scores: list[float] = []
    for item in _trend_history(report, reports):
        summary = _horizon_summary(item)
        entry = summary.get(horizon) if isinstance(summary, dict) else None
        score = entry.get("max_score") if isinstance(entry, dict) else None
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            scores.append(max(0.0, min(1.0, float(score))))
    return scores


def _trend_threshold(report: dict[str, Any], horizon: str) -> float | None:
    summary = _horizon_summary(report)
    entry = summary.get(horizon) if isinstance(summary, dict) else None
    threshold = entry.get("threshold") if isinstance(entry, dict) else None
    if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
        return max(0.0, min(1.0, float(threshold)))
    return None


def _svg_number(value: float) -> str:
    return f"{value:g}"


def render_confidence_sparkline(
    report: dict[str, Any],
    horizon: str,
    *,
    reports: list[dict[str, Any]] | None = None,
) -> str:
    """Inline SVG of this horizon's best score over the last issues, or nothing."""
    scores = _trend_scores(report, reports, horizon)
    if len(scores) < TREND_MIN_POINTS:
        return ""
    threshold = _trend_threshold(report, horizon)
    count = len(scores)
    step = SPARKLINE_WIDTH / (count - 1)
    # Scale to the observed range (threshold included) so small moves stay visible.
    values = list(scores) + ([threshold] if threshold is not None else [])
    low, high = min(values), max(values)
    pad = max((high - low) * 0.15, 0.02)
    low, high = max(0.0, low - pad), min(1.0, high + pad)
    span = (high - low) or 1.0

    def y_of(value: float) -> float:
        return SPARKLINE_HEIGHT * (1.0 - (value - low) / span)

    points = " ".join(
        f"{_svg_number(index * step)},{_svg_number(y_of(score))}"
        for index, score in enumerate(scores)
    )
    threshold_line = ""
    threshold_attr = ""
    if threshold is not None:
        threshold_y = _svg_number(y_of(threshold))
        threshold_attr = f' data-threshold="{threshold:.2f}"'
        threshold_line = (
            f'<line class="sparkline-threshold" x1="0" y1="{threshold_y}" '
            f'x2="{_svg_number(SPARKLINE_WIDTH)}" y2="{threshold_y}" '
            f'stroke="var(--meter-threshold)" stroke-width="2" stroke-dasharray="3 3" '
            'vector-effect="non-scaling-stroke"></line>'
        )
    if threshold is not None:
        aria_en = f"Best score over the last {count} issues, gate {threshold:.2f}"
    else:
        aria_en = f"Best score over the last {count} issues"
    unit_singular, unit_plural = _TREND_PERIODS.get(str(report.get("cadence", "")), ("week", "weeks"))
    left_en = f"{count} {unit_singular if count == 1 else unit_plural} ago"
    return (
        f'<figure class="sparkline" data-points="{count}"{threshold_attr}>'
        f'<svg class="sparkline-svg" viewBox="0 0 {_svg_number(SPARKLINE_WIDTH)} '
        f'{_svg_number(SPARKLINE_HEIGHT)}" preserveAspectRatio="none" role="img" '
        f'aria-label="{html.escape(aria_en, quote=True)}" focusable="false">'
        f"{threshold_line}"
        f'<polyline class="sparkline-line" points="{points}" fill="none" '
        'stroke="var(--meter-fill)" stroke-width="2" '
        'vector-effect="non-scaling-stroke"></polyline>'
        "</svg>"
        f'<figcaption class="sparkline-ends">'
        f'<span class="sparkline-start">{_t(left_en)}</span>'
        f'<span class="sparkline-end">{_t("this issue")}</span>'
        "</figcaption></figure>"
    )


def _format_utc_minute(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError:
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.astimezone(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")


def _status_badge(css: str, en: str, extra: str = "") -> str:
    return f'<span class="badge {css}"{extra}>{_t(en)}</span>'


def _status_badge_for(status: Any) -> str:
    css, en = _STATUS_BADGES.get(str(status), _STATUS_BADGES["unknown"])
    return _status_badge(css, en)


def _sym(symbol: Any) -> str:
    return f'<span class="sym">{html.escape(str(symbol))}</span>'


def _horizon_summary(report: dict[str, Any]) -> dict[str, Any] | None:
    decisions = report.get("final_decisions")
    if not isinstance(decisions, dict):
        return None
    summary = decisions.get("horizon_summary")
    return summary if isinstance(summary, dict) else None


def _horizon_summary_cell(
    report: dict[str, Any], horizon: str, summary: dict[str, Any] | None = None
) -> str:
    summary = _horizon_summary(report) if summary is None else summary
    if summary is None:
        return ""
    entry = summary.get(horizon)
    if not isinstance(entry, dict):
        return _t("Not evaluated")
    max_score = entry.get("max_score")
    if isinstance(max_score, (int, float)) and not isinstance(max_score, bool):
        score_html = f'<span class="num">{max_score:.2f}</span>'
    else:
        score_html = _t("Not evaluated")
    threshold = entry.get("threshold")
    if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
        gate = f'<span class="gate">/ {_t("gate")} <span class="num">{threshold:.2f}</span></span>'
        return f"{score_html} {gate}"
    return score_html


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
    checks = report.get("input_checks")
    if not isinstance(checks, list):
        return (
            '<p class="small muted">'
            + _t("Input status not recorded (legacy report format); this does not mean inputs were complete.")
            + "</p>"
            + _recorded_input_blockers(report)
        )
    counts: dict[str, int] = {}
    for item in checks:
        if isinstance(item, dict):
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


def _facts_strip(report: dict[str, Any], *, status_html: str) -> str:
    as_of = str(report.get("as_of", ""))
    generated = _format_utc_minute(report.get("generated_at"))
    expires = _format_utc_minute(report.get("expires_at"))
    rows = [
        (_t("Report date"),
         f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time>'),
        (_t("Cadence"), _cadence_html(report)),
        (_t("Generated"),
         f'<span class="num">{html.escape(generated)}</span>' if generated else _not_recorded()),
        (_t("Valid until"),
         f'<span class="num">{html.escape(expires)}</span>' if expires
         else _not_recorded("Not recorded (legacy report)")),
        (_t("Status"), status_html),
    ]
    return '<dl class="facts">' + "".join(
        f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in rows
    ) + "</dl>"


def _theme_cell(report: dict[str, Any]) -> str:
    summary = report.get("summary")
    theme_ids = summary.get("top_theme_ids", []) if isinstance(summary, dict) else []
    text = format_theme_ids(theme_ids)
    if text == "None":
        return _t("None")
    return html.escape(text)


def horizon_pick_score(pick: dict[str, Any], horizon: str) -> float:
    score = pick.get("horizon_scores", {}).get(horizon, {}).get("score")
    return float(score) if isinstance(score, (int, float)) else as_sortable_float(pick.get("combined_score"))


def as_sortable_float(value: Any) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def ranked_horizon_picks(final_picks: list[dict[str, Any]], horizon: str) -> list[dict[str, Any]]:
    primary_picks = [pick for pick in final_picks if pick.get("primary_horizon") == horizon]
    if horizon == "long" and not primary_picks:
        picks = [
            pick
            for pick in final_picks
            if pick.get("horizon_actions", {}).get(horizon) in {"recommend", "watch"}
        ]
    else:
        picks = primary_picks
    return sorted(picks, key=lambda pick: (-horizon_pick_score(pick, horizon), str(pick.get("symbol", ""))))


def horizon_display_meta(pick: dict[str, Any], horizon: str) -> tuple[str, str, float]:
    labels = {"short": "Short", "medium": "Medium", "long": "Long"}
    windows = {"short": "1-10 trading days", "medium": "2-12 weeks", "long": "1-3 years"}
    if pick.get("primary_horizon") == horizon:
        label = str(pick.get("primary_horizon_label") or labels.get(horizon, ""))
        window = str(pick.get("primary_horizon_window") or windows.get(horizon, ""))
        score = as_sortable_float(pick.get("combined_score"))
        return label, window, score
    score = horizon_pick_score(pick, horizon)
    return labels.get(horizon, ""), windows.get(horizon, ""), score


def render_final_card(pick: dict[str, Any], *, rank: int, horizon: str) -> str:
    symbol = html.escape(str(pick.get("symbol", "")))
    name = html.escape(str(pick.get("name", "")))
    card_id = f"p-{horizon}-{symbol}"

    def field(en: str, text: Any) -> str:
        return f"<dt>{_t(en)}</dt><dd>{html.escape(str(text or ''))}</dd>"

    return f"""
    <article class="pick" aria-labelledby="{card_id}">
      <div class="pick-head"><span class="rank">{_t(f"Pick #{rank}")}</span>
        <h3 class="pick-sym" id="{card_id}">{symbol}</h3></div>
      <p class="pick-name">{name}</p>
      <dl>{field("Background", pick.get("business_summary", ""))}{field("Rationale", pick.get("prospect_summary", ""))}{field("Key risks", pick.get("risk_summary", ""))}</dl>
    </article>
    """


def displayed_horizon_symbols(report: dict[str, Any], horizon: str) -> list[str]:
    decisions = report.get("final_decisions", {})
    if not isinstance(decisions, dict):
        return []
    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    return [
        str(pick.get("symbol", "")).strip()
        for pick in ranked_horizon_picks(final_picks, horizon)
        if str(pick.get("symbol", "")).strip()
    ]


def _all_thresholds_checked(report: dict[str, Any]) -> bool:
    return ranking_evidence_complete(report)


def _join_en_items(items: list[str], *, limit: int = 5, empty: str = "None") -> str:
    cleaned = []
    seen = set()
    for item in items:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        cleaned.append(text)
        seen.add(text)
    if not cleaned:
        return empty
    visible = cleaned[:limit]
    suffix = " et al." if len(cleaned) > limit else ""
    return ", ".join(visible) + suffix


def format_horizon_conclusion_en(report: dict[str, Any]) -> str:
    parts = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        symbols = displayed_horizon_symbols(report, horizon)
        label = _HORIZON_LABELS[horizon][0]
        value = _join_en_items(symbols, empty="no stable conclusion")
        parts.append(f"{label}: {value}")
    return "; ".join(parts)


def format_momentum_factor_summary_en(report: dict[str, Any]) -> str:
    theme_momentum = report.get("theme_momentum", {})
    if not isinstance(theme_momentum, dict) or not theme_momentum.get("available"):
        if not index_inputs_verified(report):
            return "Theme momentum could not be used for ranking this period."
        return "No stable theme ranking is available this period."
    themes = [theme for theme in theme_momentum.get("top_themes", []) if isinstance(theme, dict)]
    names = [str(theme.get("theme_name") or theme.get("theme_id") or "") for theme in themes[:4]]
    sectors = [str(theme.get("sector") or "") for theme in themes[:4]]
    sector_text = _join_en_items(sectors, limit=3, empty="no clear sector")
    theme_text = _join_en_items(names, limit=4, empty="no clear theme")
    if sector_text == "no clear sector":
        return f"Notable directions this period included {theme_text}."
    return (
        f"Notable directions this period were mainly in {sector_text}, "
        f"with representative themes including {theme_text}."
    )


def format_report_takeaway_en(report: dict[str, Any]) -> str:
    has_long = bool(displayed_horizon_symbols(report, "long"))
    has_medium = bool(displayed_horizon_symbols(report, "medium"))
    has_short = bool(displayed_horizon_symbols(report, "short"))
    if has_long and has_medium and has_short:
        return "Overall, conclusions show cross-horizon agreement; watch whether the trend persists and how risk events evolve."
    if has_long and has_medium:
        return "Overall, conclusions lean medium-to-long term; the short horizon is not emphasised, and persistence depends on the trend and fundamentals."
    if has_medium:
        return "Overall, conclusions lean medium term; the short horizon is not emphasised, and persistence depends on the trend and fundamentals."
    if has_long:
        return "Overall, signals lean long term; short and medium horizons have no stable ranking."
    if has_short:
        return "Overall, only a short-horizon opportunity appears; persistence still needs confirmation from later data."
    if not index_inputs_verified(report):
        return "Overall, inputs are incomplete this period, so this empty result cannot be read as signals below the gate; see input status below."
    if not _all_thresholds_checked(report):
        return "Overall, ranking evidence is missing for one or more horizons, so whether signals met the gate remains unknown."
    return "Overall, the system has not formed a stable conclusion this period; wait for clearer theme and price confirmation."


def render_report_lead(report: dict[str, Any]) -> str:
    return html.escape(
        " ".join(
            [
                f"This period: {format_horizon_conclusion_en(report)}.",
                format_momentum_factor_summary_en(report),
                format_report_takeaway_en(report),
            ]
        )
    )


def _horizon_themes_html(report: dict[str, Any]) -> str:
    summary = report.get("summary")
    theme_ids = summary.get("top_theme_ids", []) if isinstance(summary, dict) else []
    if not isinstance(theme_ids, list):
        theme_ids = []
    labels = [theme_label(theme_id) for theme_id in theme_ids if theme_label(theme_id)]
    if not labels:
        return f'<div class="hz-themes"><span class="none">{_t("No themes")}</span></div>'
    tags = "".join(f'<span class="theme-tag">{html.escape(label)}</span>' for label in labels)
    return f'<div class="hz-themes">{tags}</div>'


def _confidence_meter(horizon: str, summary: dict[str, Any] | None) -> str:
    entry = summary.get(horizon) if isinstance(summary, dict) else None
    if not isinstance(entry, dict):
        return ""
    score = entry.get("max_score")
    threshold = entry.get("threshold")
    has_score = isinstance(score, (int, float)) and not isinstance(score, bool)
    has_threshold = isinstance(threshold, (int, float)) and not isinstance(threshold, bool)
    if not has_score and not has_threshold:
        return ""
    score_value = max(0.0, min(1.0, float(score))) if has_score else None
    threshold_value = max(0.0, min(1.0, float(threshold))) if has_threshold else None
    value_pct = f"{score_value * 100:g}%" if score_value is not None else "0%"
    threshold_pct = f"{threshold_value * 100:g}%" if threshold_value is not None else "100%"
    score_text = f"{score_value:.2f}" if score_value is not None else ""
    label_en = f"Confidence {score_text}" if score_text else "Confidence not evaluated"
    gate_value = f"{threshold_value:.2f}" if threshold_value is not None else ""
    gate_html = f'<span class="meter-gate">{_t("Gate")} <span class="num">{gate_value}</span></span>' if gate_value else ""
    aria_now = f"{score_value:.3f}" if score_value is not None else "0"
    aria_en = "Confidence" if score_text else "Confidence not evaluated"
    style = f"--meter-value: {value_pct}; --meter-threshold: {threshold_pct}"
    return (
        f'<div class="meter" role="meter" aria-valuemin="0" aria-valuemax="1" '
        f'aria-valuenow="{aria_now}" '
        f'aria-label="{html.escape(aria_en, quote=True)}">'
        f'<div class="meter-head"><span class="meter-score">{_t(label_en)}</span>{gate_html}</div>'
        f'<span class="meter-track" style="{style}">'
        f'<span class="meter-fill"></span>'
        f'<span class="meter-threshold"><span class="visually-hidden">'
        f'{_t("Threshold mark")}</span></span>'
        "</span></div>"
    )


def render_final_decisions_html(
    report: dict[str, Any], *, reports: list[dict[str, Any]] | None = None
) -> str:
    decisions = report.get("final_decisions", {})
    if not decisions:
        return ""
    summary = _horizon_summary(report)
    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    columns = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        en_label, en_window = _HORIZON_LABELS[horizon]
        horizon_picks = ranked_horizon_picks(final_picks, horizon)
        cards = [
            render_final_card(pick, rank=index, horizon=horizon)
            for index, pick in enumerate(horizon_picks, start=1)
        ]
        body = "".join(cards)
        if not body:
            # Verified wording is itself a claim: it needs the same complete-input
            # predicate as the verified-empty notice, plus this horizon's evidence.
            if index_inputs_verified(report) and index_threshold_unmet(report, horizon):
                body = (
                    '<div class="hz-empty">'
                    f'<strong>{_t("Verified: stay in cash")}</strong>'
                    f'<span class="hz-empty-note">'
                    f'{_t("No candidate cleared the gate; staying in cash is not a trade instruction.")}'
                    "</span></div>"
                )
            else:
                # Fresh inputs alone do not prove a candidate ranking was evaluated,
                # so an unverified or incomplete result stays conservative.
                body = (
                    f'<p class="empty-col">{_t("No recommendation this period")}'
                    f'<span class="reason">{_t("See input status below for the reason.")}</span></p>'
                )
        symbols = displayed_horizon_symbols(report, horizon)
        if symbols:
            conclusion = "".join(_sym(symbol) for symbol in symbols)
        elif index_threshold_unmet(report, horizon):
            conclusion = _t("No qualifying names")
        else:
            conclusion = _t("No formed conclusion")
        scoreline = ""
        if summary is not None:
            scoreline = (
                f'<div class="scoreline">{_t("Max score: ")}'
                f"{_horizon_summary_cell(report, horizon, summary)}</div>"
            )
        columns.append(
            f"""
            <section class="col hz-card" aria-labelledby="h-{horizon}">
              <div class="col-head"><div class="hz-head"><h3 id="h-{horizon}">{_t(en_label)}
                <span class="hz-window">{_t(en_window)}</span></h3></div>
                <p class="hz-conclusion">{conclusion}</p>{scoreline}
                {_confidence_meter(horizon, summary)}
                {render_confidence_sparkline(report, horizon, reports=reports)}
                {_horizon_themes_html(report)}
              </div>
              <div class="col-body">{body}</div>
            </section>
            """
        )
    threshold_tip = _tip(
        "Gate note",
        _t("Meeting the score gate alone is not a recommendation. “Not evaluated” is not zero."),
    )
    aside = _t("Final public picks only; watchlist and overflow candidates are excluded")
    return f"""
    <section class="panel section" id="conclusions" aria-labelledby="conclusions-h">
      <div class="panel-head"><h2 id="conclusions-h">{_t("Final conclusions by horizon")}</h2>
        <span class="aside">{aside}</span></div>
      <div class="cols">{''.join(columns)}</div>
      <div class="panel-body tips">{threshold_tip}</div>
    </section>
    """


def render_theme_first_candidates_html(report: dict[str, Any]) -> str:
    candidates = report.get("theme_first_candidates", [])
    if not candidates:
        return ""
    cards = []
    for candidate in candidates:
        theme_ids = format_candidate_theme_ids(candidate)
        primary_theme = theme_label(candidate.get("primary_theme_id"), candidate.get("primary_theme_name"))
        reasons = candidate.get("reasons", [])
        reason = reasons[0] if reasons else ""
        cards.append(
            f"""
            <article class="candidate-card">
              <header>
                <span class="rank">#{html.escape(str(candidate.get('rank', '')))}</span>
                <div>
                  <h3>{html.escape(str(candidate.get('symbol', '')))}</h3>
                  <p>{html.escape(str(candidate.get('industry_background', '')))}</p>
                </div>
              </header>
              <dl>
                <div><dt>Theme</dt><dd>{html.escape(primary_theme)}</dd></div>
                <div><dt>Momentum score</dt><dd>{html.escape(display_number(candidate.get('symbol_momentum_score')))}</dd></div>
                <div><dt>3-month return</dt><dd>{html.escape(display_percent(candidate.get('return_3m')))}</dd></div>
                <div><dt>Event evidence</dt><dd>{html.escape(str(candidate.get('source_confirmation', '')))}</dd></div>
                <div><dt>Current status</dt><dd>{html.escape(str(candidate.get('advisor_status', '')))}</dd></div>
              </dl>
              <p><strong>Why listed:</strong> {html.escape(str(candidate.get('recommendation_summary') or reason))}</p>
              <p><strong>Key risks:</strong> {html.escape(str(candidate.get('risk_summary', '')))}</p>
              <p><strong>Related themes:</strong> {html.escape(theme_ids)}</p>
            </article>
            """
        )
    return f"""
    <section class="theme-candidates">
      <h2>Theme candidates (explanatory material, not final conclusions)</h2>
      <p><strong>Purpose:</strong> This only explains which stocks entered the theme and momentum candidate pool; the public page shows final conclusions by default.</p>
      <p><strong>How to read it:</strong> This is a non-personalised model stock pool, not a buy list. "No clear event catalyst" means the name comes mainly from theme and momentum ranking, without stable news, policy or company-event evidence.</p>
      <div class="candidate-grid">{''.join(cards)}</div>
    </section>
    """


def render_theme_momentum_html(report: dict[str, Any]) -> str:
    theme_momentum = report.get("theme_momentum", {})
    if not theme_momentum.get("available"):
        return ""
    rows = []
    for theme in theme_momentum.get("top_themes", []):
        symbols = ", ".join(theme.get("top_symbols", [])) or "None"
        theme_name = theme_label(theme.get("theme_id"), theme.get("theme_name"))
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(theme.get('rank', '')))}</td>"
            f"<td>{html.escape(theme_name)}</td>"
            f"<td>{html.escape(sector_label(theme.get('sector', '')))}</td>"
            f"<td>{html.escape(display_number(theme.get('momentum_score')))}</td>"
            f"<td>{html.escape(display_percent(theme.get('breadth_3m')))}</td>"
            f"<td>{html.escape(symbols)}</td>"
            "</tr>"
        )
    return f"""
    <section class="theme-momentum">
      <h2>Theme momentum</h2>
      <p>Research-only theme ranking. Snapshot date: {html.escape(str(theme_momentum.get('as_of', '')))}. Theme momentum only flags strong themes and candidates; it does not change any rating.</p>
      <table>
        <thead><tr><th>Rank</th><th>Theme</th><th>Sector</th><th>Score</th><th>3-month breadth</th><th>Representative symbols</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </section>
    """

def _page_chrome(
    *,
    title: str,
    current: str,
    body: str,
    crumbs: str = "",
    provenance: str = "",
    issue: str = "",
) -> str:
    latest_attr = ' aria-current="page"' if current == "latest" else ""
    archive_attr = ' aria-current="page"' if current == "archive" else ""
    rss_attr = ' aria-current="page"' if current == "rss" else ""
    links = [
        f'<li><a href="index.html"{latest_attr}>{_t("Latest")}</a></li>',
        f'<li><a href="archive.html"{archive_attr}>{_t("Archive")}</a></li>',
        (
            f'<li><a href="{html.escape(METHOD_DOC_URL, quote=True)}">Method</a></li>'
        ),
        f'<li><a href="feed.xml"{rss_attr}>RSS</a></li>',
    ]
    return f"""<!doctype html>
<html lang="en" data-theme="auto">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<link rel="icon" type="image/svg+xml" href="{SITE_ICON_FILENAME}">
<link rel="alternate" type="application/rss+xml" title="Quant Advisor Research RSS" href="feed.xml">
<style>{SITE_BASE_CSS}{_PAGE_CSS.get(current, REPORT_PAGE_CSS)}{SITE_MEDIA_CSS}</style>
</head>
<body>
<a class="skip-link" href="#content">{_t("Skip to content")}</a>
<header class="masthead">
  <div class="wrap">
    <div class="nameplate"><a class="brand" href="index.html">{_t("Advisory Research")}</a>
      <div class="issue">{issue}</div></div>
    <nav class="primary-nav" aria-label="Site navigation"><ul>{''.join(links)}</ul>
      <p class="research-only">{_t("Research only. Not investment advice.")}</p>
      <button type="button" class="theme-toggle" hidden aria-label="Colour theme"><svg viewBox="0 0 16 16" aria-hidden="true" focusable="false"><circle class="disc" cx="8" cy="8" r="6"></circle><path class="half" d="M8 2a6 6 0 0 0 0 12z"></path></svg></button>
    </nav>
  </div>
  {provenance}
</header>
<main id="content" tabindex="-1"><div class="wrap">
{crumbs}{body}
</div></main>
<footer class="site-footer"><div class="wrap">
  <div class="disclaimer" id="disclaimer">
    <p><strong>{_t("Disclaimer")}</strong></p>
    <p>{_t("Investing involves risk. Content on this site is model research output for a general audience. It is not personalised, and it is not investment advice, an offer, or a promise of returns. Past research conclusions do not indicate future results.")}</p>
    <p>{_t("A report is no longer a current conclusion after its expiry time; past reports are kept for reference only.")}</p>
  </div>
  <ul>
    <li><a href="index.html">{_t("Latest report")}</a></li>
    <li><a href="archive.html">{_t("Archive")}</a></li>
    <li><a href="{METHOD_DOC_URL}">Method (system design document)</a></li>
    <li><a href="feed.xml">{_t("RSS feed")}</a></li>
    <li><a href="{MAIN_SITE_URL}">QuantStrategyLab</a></li>
  </ul>
</div></footer>
<script>{SITE_SCRIPT_JS}</script>
</body>
</html>
"""


def _row_state_class(status: Any) -> str:
    text = str(status or "unknown")
    if text == "stale":
        return "row-stale"
    if text in {"missing", "invalid"}:
        return "row-excluded"
    if text in {"unknown", "unverified"}:
        return "row-unknown"
    return ""


def _input_checks_section(report: dict[str, Any]) -> str:
    checks = report.get("input_checks")
    if not isinstance(checks, list):
        blockers = _recorded_input_blockers(report)
        if not blockers:
            return ""
        return (
            '<section class="panel section" id="inputs" aria-labelledby="inputs-h">'
            f'<div class="panel-head"><h2 id="inputs-h">{_t("Input status")}</h2></div>'
            f'<div class="panel-body">{blockers}</div></section>'
        )
    rows = []
    for item in checks:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", ""))
        known_name = _CHECK_NAME_PAIRS.get(name)
        if known_name is None:
            # Unknown check names may be internal resource identifiers.  Show a
            # generic label and never echo the raw value in public HTML.
            name_en = "Other inputs"
            code_html = ""
        else:
            name_en = known_name
            code_html = f' <code>{html.escape(name)}</code>'
        status = str(item.get("status", "unknown"))
        detail = str(item.get("detail", ""))
        as_of = item.get("as_of")
        if as_of:
            date_html = (
                f'<time datetime="{html.escape(str(as_of), quote=True)}">'
                f"{html.escape(str(as_of))}</time>"
            )
        else:
            date_html = _not_recorded()
        row_class = _row_state_class(status)
        row_attr = f' class="{row_class}"' if row_class else ""
        rows.append(
            f'<tr{row_attr}><th scope="row" data-h="Input"><span>{_t(name_en)}</span>'
            f'{code_html}</th>'
            f'<td class="status-cell" data-h="Status">{_status_badge_for(status)}</td>'
            f'<td class="num" data-h="Data as of">{date_html}</td>'
            f'<td data-h="Detail (source code)"><code>{html.escape(detail)}</code></td></tr>'
        )
    if rows:
        table = (
            '<table class="stack evidence-table"><thead><tr>'
            f'<th scope="col">{_t("Input")}</th><th scope="col">{_t("Status")}</th>'
            f'<th scope="col" class="num">{_t("Data as of")}</th>'
            f'<th scope="col">{_t("Detail")}</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        table = f'<div class="panel-body muted">{_t("No input checks were declared.")}</div>'
    # The conservative empty state points here, so open the evidence when the
    # page's own inputs are not fully verified.
    open_attr = "" if index_inputs_verified(report) else " open"
    return f"""
    <details class="panel evidence section" id="inputs"{open_attr}>
      <summary><span class="panel-title" id="inputs-h">{_t("Input status")}</span>
        <span class="aside">{_t("Evidence table")}</span></summary>
      {table}
      <div class="legend small muted">{_t("“Available” for CSV inputs means parsed, not freshness-verified. Unrecorded dates are never replaced with the report date.")}</div>
    </details>
    """


def _sources_section(report: dict[str, Any]) -> str:
    sources = report.get("sources")
    if not isinstance(sources, list):
        return ""
    if sources:
        rows = []
        for item in sources:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", ""))
            source_type = str(item.get("type", ""))
            status = str(item.get("status", "unknown"))
            fetched = _format_utc_minute(item.get("fetched_at"))
            fetched_html = (
                f'<span class="num">{html.escape(fetched)}</span>' if fetched
                else _not_recorded("Not fetched")
            )
            row_class = _row_state_class(status)
            row_attr = f' class="{row_class}"' if row_class else ""
            rows.append(
                f'<tr{row_attr}>'
                f'<td data-h="Link"><a class="src-url" '
                f'href="{html.escape(url, quote=True)}" rel="nofollow noopener noreferrer">'
                f"{html.escape(url)}</a></td>"
                f'<td data-h="Type"><code>{html.escape(source_type)}</code></td>'
                f'<td class="status-cell" data-h="Status">{_status_badge_for(status)}</td>'
                f'<td class="num" data-h="Fetched">{fetched_html}</td></tr>'
            )
        table = (
            '<table class="stack"><thead><tr>'
            f'<th scope="col">{_t("Link")}</th><th scope="col">{_t("Type")}</th>'
            f'<th scope="col">{_t("Status")}</th><th scope="col">{_t("Fetched")}</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        table = f'<div class="panel-body muted">{_t("No source links were declared by this period’s inputs.")}</div>'
    return f"""
    <section class="panel section" id="sources" aria-labelledby="sources-h">
      <div class="panel-head"><h2 id="sources-h">{_t("Source links")}</h2></div>
      {table}
      <div class="legend small muted">{_t("Links are declared by input data. Listing a link does not mean it was retrieved or verified, nor that the list covers all upstream evidence.")}</div>
    </section>
    """


def _method_disclaimer_section() -> str:
    method_note = _t("Conclusions combine theme momentum, market confirmation and policy/news evidence; "
        "the full method, sample period and disclaimer are in the method documentation.")
    visible_line = _t("This report is non-personalised research output and not investment advice; "
        "the method and disclaimer are in this section.")
    return f"""
    <section class="panel section" id="disclaimer-sec" aria-labelledby="disc-h">
      <div class="panel-head"><h2 id="disc-h">{_t("Method and disclaimer")}</h2></div>
      <div class="panel-body">
        <p class="method-line small muted">{visible_line}</p>
        <div class="tips">
          {_tip("Method", method_note)}
          <a class="method-link" href="{html.escape(METHOD_DOC_URL, quote=True)}">Method documentation</a>
          {_tip(
              "Disclaimer",
              _t("This report is non-personalised research output. It is not investment advice and contains no position sizes, allocations or return promises."),
          )}
        </div>
      </div></section>
    """


def _report_toc(report: dict[str, Any]) -> str:
    toc_items = [
        ("summary", _t("Summary")),
        ("conclusions", _t("Final conclusions by horizon")),
    ]
    if isinstance(report.get("input_checks"), list) or _recorded_input_blockers(report):
        toc_items.append(("inputs", _t("Input status")))
    if isinstance(report.get("sources"), list):
        toc_items.append(("sources", _t("Source links")))
    toc_items.append(("disclaimer-sec", _t("Method and disclaimer")))
    return "".join(f'<li><a href="#{anchor}">{label}</a></li>' for anchor, label in toc_items)


def _research_issue_body(report: dict[str, Any], *, published_at: str | None) -> str:
    """Permanent copy of a research issue: the desk plus method, inputs and sources."""
    sections = report["research_sections"]
    return (
        render_desk_lead(report, _verdicts(report, gaps_anchor="inputs"))
        + render_desk_sections(sections)
        + f'<section class="desk desk-notes">{_data_notes(report, with_checks=False)}'
        + f"{render_method_notes(sections, published_at=published_at)}</section>"
        + _input_checks_section(report)
        + _sources_section(report)
        + _method_disclaimer_section()
    )


def _research_index_body(report: dict[str, Any], recent_reports: list[dict[str, Any]]) -> str:
    full_issue = html.escape(report_filename(report), quote=True)
    return (
        render_desk_lead(report, _verdicts(report))
        + render_desk_sections(report["research_sections"])
        + f'<section class="desk desk-notes">{_data_notes(report)}{_past_issues(recent_reports)}</section>'
        + f'<p><a href="{full_issue}">Permanent copy of this issue, with method and input records</a></p>'
    )


def render_report_html(
    report: dict[str, Any],
    *,
    reports: list[dict[str, Any]] | None = None,
    published_at: str | None = None,
) -> str:
    cadence = str(report.get("cadence", ""))
    cadence_en = CADENCE_LABELS_EN.get(cadence, cadence.title())
    as_of = str(report.get("as_of", ""))
    title = f"Advisory Research {cadence_en} Review - {as_of}"
    crumbs = (
        '<nav class="crumbs" aria-label="Breadcrumb">'
        f'<a href="index.html">{_t("Home")}</a> / '
        f'<a href="archive.html">{_t("Archive")}</a> / '
        f'<span aria-current="page">{html.escape(as_of)} {_cadence_html(report)}</span></nav>'
    )
    expires_text = str(report.get("expires_at") or "").strip()
    if expires_text:
        expires_day = expires_text[:10]
        status = (
            _status_badge("b-ok", "Current", " data-when-current hidden")
            + _status_badge("b-warn", "Expired", " data-when-expired hidden")
            + f'<noscript>{_status_badge("b-unk", "See validity")}</noscript>'
        )
        banner = (
            '<div class="notice n-warn" role="note" data-when-expired hidden>'
            f'<p><strong>{_t("This report has expired.")}</strong></p>'
            f'<p>{_t(f"It was valid until {expires_day}. It is no longer a current public conclusion and is kept for reference only.")} '
            f'<a href="index.html">{_t("See the latest report")}</a></p></div>'
        )
    else:
        status = _status_badge("b-unk", "Expiry not recorded")
        banner = (
            '<div class="notice" role="note">'
            f'<p><strong>{_t("Legacy report format (v5).")}</strong></p>'
            f'<p>{_t("This report does not record an expiry time, input checks or a source list. Their absence does not mean inputs were complete or that the report is still current.")}</p>'
            '</div>'
        )
    toc = _report_toc(report)
    contract_version = str(
        report.get("contract_version") or f"model_recommendations.v{report.get('schema_version', '')}"
    )
    if has_research_sections(report):
        return _page_chrome(
            title=title,
            current="",
            crumbs=crumbs,
            issue=_issue_block(report, reports=reports),
            body=banner + _research_issue_body(report, published_at=published_at),
        )
    summary_lead = render_report_lead(report)
    empty_conclusion = render_index_empty_conclusion(report)
    conclusions_html = render_final_decisions_html(report, reports=reports)
    summary_panel = f"""
        <section class="panel" id="summary" aria-labelledby="summary-h">
          <div class="panel-head"><h2 id="summary-h">{_t("Summary")}</h2>
            <span class="aside mono">{html.escape(contract_version)}</span></div>
          <div class="panel-body"><p class="lead">{summary_lead}</p></div>
          {empty_conclusion}
          {_facts_strip(report, status_html=status)}
        </section>
    """
    body = f"""<div class="report-grid">
      <div class="side">
        <nav class="panel toc" aria-label="On this page">
          <div class="panel-head"><h2>{_t("On this page")}</h2></div>
          <ol>{toc}</ol></nav>
        <aside class="panel archive-sidebar" aria-labelledby="archive-side-h">
          <h2 id="archive-side-h">{_t("Archive")}</h2>
          <ul>
            <li><a href="archive.html">{_t("All reports")}</a></li>
            <li><a href="feed.xml">{_t("RSS feed")}</a></li>
          </ul>
        </aside>
      </div>
      <article>
        <h1>{_t(f"{cadence_en} review, {format_day(as_of)}")}</h1>
        {banner}
        {summary_panel}
        {conclusions_html}
        {_input_checks_section(report)}
        {_sources_section(report)}
        {_method_disclaimer_section()}
      </article></div>"""
    return _page_chrome(
        title=title,
        current="",
        body=body,
        crumbs=crumbs,
        provenance=_provenance_strip(report),
        issue=_issue_block(report, reports=reports),
    )


def _input_gap_counts(report: dict[str, Any]) -> tuple[int, int]:
    checks = report.get("input_checks")
    items = [item for item in checks if isinstance(item, dict)] if isinstance(checks, list) else []
    return sum(item.get("status") in {"missing", "invalid", "stale"} for item in items), len(items)


def _verdicts(report: dict[str, Any], *, gaps_anchor: str = "data") -> str:
    """Published conclusions by horizon, next to the lead of a research issue."""
    summary = _horizon_summary(report)
    rows = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        label, window = _HORIZON_LABELS[horizon]
        symbols = displayed_horizon_symbols(report, horizon)
        conclusion = "".join(_sym(symbol) for symbol in symbols) or _t("None this issue")
        score = _horizon_summary_cell(report, horizon, summary) if summary is not None else ""
        score_html = f"<small>Top score {score}</small>" if score else ""
        rows.append(f"<div><dt>{_t(label)}<small>{_t(window)}</small></dt><dd>{conclusion}{score_html}</dd></div>")
    gaps, total = _input_gap_counts(report)
    gap_html = ""
    if gaps:
        text = f"{number_word(gaps).capitalize()} of {number_word(total)} inputs {'is' if gaps == 1 else 'are'} missing or stale."
        gap_html = f' <a href="#{gaps_anchor}">{_t(text)}</a>'
    return (
        '<aside class="verdicts" aria-labelledby="verdicts-h"><h2 id="verdicts-h">Conclusions by horizon</h2>'
        f'<dl>{"".join(rows)}</dl><p>Passing the score gate is not enough on its own.{gap_html}</p></aside>'
    )


def _data_notes(report: dict[str, Any], *, with_checks: bool = True) -> str:
    rows = data_rows(report["research_sections"])
    checks = report.get("input_checks")
    for item in checks if with_checks and isinstance(checks, list) else []:
        # An unknown check name may be an internal identifier and is never echoed.
        if not isinstance(item, dict):
            continue
        status = str(item.get("status", "unknown"))
        label = _CHECK_NAME_PAIRS.get(str(item.get("name")), "Other input")
        value = _STATUS_BADGES.get(status, _STATUS_BADGES["unknown"])[1]
        rows.append((label, value, status in {"missing", "invalid", "stale"}))
    body = "".join(
        f'<li><span>{_t(label)}</span><span{" class=neg" if gap else ""}>{_t(value)}</span></li>'
        for label, value, gap in rows
    )
    return f'<div id="data"><h2>Data behind this issue</h2><ul class="rows">{body}</ul></div>'


def _past_issues(reports: list[dict[str, Any]]) -> str:
    rows = []
    for report in reports:
        as_of = str(report.get("as_of", ""))
        count = len(_published_picks(report))
        picks = "No picks" if count == 0 else "1 pick" if count == 1 else f"{count} picks"
        rows.append(
            f'<li><a href="{html.escape(report_filename(report), quote=True)}">'
            f'<time datetime="{html.escape(as_of, quote=True)}">{_t(format_day(as_of))}</time></a><span>{picks}</span></li>'
        )
    rows.append('<li><a href="archive.html"><b>All issues</b></a></li>')
    return f'<div><h2>Past issues</h2><ul class="rows">{"".join(rows)}</ul></div>'


def horizon_summary_symbols(report: dict[str, Any], horizon: str) -> list[str]:
    decisions = report.get("final_decisions", {})
    buckets = decisions.get("horizon_buckets", {}) if isinstance(decisions, dict) else {}
    primary_symbols = [str(symbol) for symbol in buckets.get(horizon, [])]
    if primary_symbols:
        return primary_symbols

    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    secondary_picks = [
        pick
        for pick in final_picks
        if pick.get("horizon_actions", {}).get(horizon) in {"recommend", "watch"}
    ]
    return [
        str(pick.get("symbol", ""))
        for pick in sorted(
            secondary_picks,
            key=lambda item: (-horizon_pick_score(item, horizon), str(item.get("symbol", ""))),
        )
        if str(pick.get("symbol", ""))
    ]


def format_horizon_summary(report: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    return [
        (horizon, label, window, horizon_summary_symbols(report, horizon))
        for horizon, label, window in HORIZON_COLUMNS
    ]


def render_symbol_tags(symbols: list[str], *, empty_label: str = "None") -> str:
    if not symbols:
        return f'<span class="none">{html.escape(empty_label)}</span>'
    return "".join(_sym(symbol) for symbol in symbols)


def render_horizon_snapshot(report: dict[str, Any], *, linked: bool = False) -> str:
    if not any(symbols for *_, symbols in format_horizon_summary(report)):
        return _not_recorded("None on any horizon")
    href = html.escape(report_filename(report), quote=True)
    cells = []
    for horizon, _label, _window, symbols in format_horizon_summary(report):
        en_label = _HORIZON_LABELS[horizon][0]
        if symbols:
            body = "".join(_sym(symbol) for symbol in symbols)
            if linked:
                body = f'<a class="rowlink" href="{href}">{body}</a>'
        else:
            body = _not_recorded("None")
        cells.append(f"<span>{_t(en_label)}</span><span>{body}</span>")
    return f'<div class="hz-mini">{"".join(cells)}</div>'


def index_inputs_verified(report: dict[str, Any]) -> bool:
    """Missing legacy/unknown freshness or input checks never prove a complete set of inputs."""
    return inputs_verified(report)


def index_threshold_unmet(report: dict[str, Any], horizon: str) -> bool:
    return threshold_unmet(report, horizon)


def render_index_horizons(report: dict[str, Any]) -> str:
    """Show final report conclusions without promoting candidates into recommendations."""
    summary = _horizon_summary(report)
    head = (
        f'<th scope="col">{_t("Horizon")}</th>'
        f'<th scope="col">{_t("Final conclusion")}</th>'
    )
    if summary is not None:
        head += f'<th scope="col" class="num">{_t("Max score / gate")}</th>'
    rows = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        en_label, en_window = _HORIZON_LABELS[horizon]
        symbols = displayed_horizon_symbols(report, horizon)
        if symbols:
            conclusion = "".join(_sym(symbol) for symbol in symbols)
        else:
            reason = (
                _t("Candidates did not meet the recommendation gate.")
                if index_threshold_unmet(report, horizon)
                else _t("See input status in the full report for the reason.")
            )
            conclusion = (
                f'<span class="none">{_t("No recommendation this period")}</span>'
                f'<span class="reason">{reason}</span>'
            )
        cells = (
            f'<th scope="row" data-h="Horizon"><span class="hz-name">{_t(en_label)}</span>'
            f'<span class="hz-window">{_t(en_window)}</span></th>'
            f'<td data-h="Final conclusion">{conclusion}</td>'
        )
        if summary is not None:
            cells += (
                f'<td class="num" data-h="Max score / gate">'
                f"{_horizon_summary_cell(report, horizon, summary)}</td>"
            )
        rows.append(f"<tr>{cells}</tr>")
    note = ""
    if summary is not None:
        note = (
            '<div class="panel-body tips">'
            + _tip(
                "Gate note",
                _t("Max score covers all evaluated candidates. Meeting the score gate alone is not a recommendation; component, freshness and market-confirmation gates still apply. “Not evaluated” means no candidate was evaluated — it is not zero."),
            )
            + "</div>"
        )
    return (
        f'<table class="stack"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>{note}'
    )


def _empty_recommendation_reason_html(report: dict[str, Any]) -> str:
    return (
        '<p class="reason">'
        + _t(format_empty_recommendation_line(report, lang="en"))
        + "</p>"
    )


def render_index_empty_conclusion(report: dict[str, Any]) -> str:
    # Emptiness is a property of the canonical final list, not of which horizon
    # cards happen to be displayable.  A report with picks but no optional
    # primary_horizon/horizon_actions data is still non-empty.
    if has_final_recommendations(report):
        return ""
    # An absent final_decisions field is not an empty recommendation result;
    # keep the legacy notice without inventing a scored-candidate explanation.
    reason = _empty_recommendation_reason_html(report) if final_decisions_recorded(report) else ""
    if _all_thresholds_checked(report):
        if all_scores_below_threshold(report):
            caveat = _t("Inputs were verified complete. The empty result is itself the conclusion: signals did not meet the gate; this is not missing data.")
        else:
            # Scores were at or above their gate, so the below-gate caveat
            # would contradict the reason line's "none entered" wording.
            caveat = _t("Inputs were verified complete. The empty result is itself the conclusion: signals did not enter the recommendation list; this is not missing data.")
        return (
            '<div class="notice n-info" role="note" style="margin:0 20px 16px">'
            f'<p><strong>{_t("No horizon produced a qualifying recommendation this period.")}</strong></p>'
            f'<p>{caveat}</p>'
            f"{reason}</div>"
        )
    if index_inputs_verified(report):
        return (
            '<div class="notice n-warn" role="note" style="margin:0 20px 16px">'
            f'<p><strong>{_t("No horizon produced a qualifying recommendation this period.")}</strong></p>'
            f'<p>{_t("Inputs were verified complete. Ranking evidence is missing for one or more horizons, so whether signals met the gate remains unknown. See the full report.")}</p>'
            f"{reason}</div>"
        )
    return (
        '<div class="notice n-warn" role="note" style="margin:0 20px 16px">'
        f'<p><strong>{_t("No horizon produced a qualifying recommendation, and inputs are incomplete.")}</strong></p>'
        f'<p>{_t("Some inputs are missing, stale or unavailable, so this empty result cannot be read as “signals below the gate”. See input status in the full report.")}</p>'
        f"{reason}</div>"
    )


def _recent_table(reports: list[dict[str, Any]]) -> str:
    if not reports:
        return (
            '<div class="panel-body"><p class="muted small" style="margin:0">'
            + _t("No earlier reports.")
            + "</p></div>"
        )
    rows = []
    for report in reports:
        as_of = str(report.get("as_of", ""))
        filename = report_filename(report)
        decisions = report.get("final_decisions", {})
        count = len(decisions.get("recommendations", [])) if isinstance(decisions, dict) else 0
        count_en = "1 pick" if count == 1 else f"{count} picks"
        rows.append(
            f'<tr class="recent-report"><td data-h="Date">'
            f'<a class="rowlink" href="{html.escape(filename, quote=True)}">'
            f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time></a></td>'
            f'<td data-h="Cadence">{_cadence_html(report)}</td>'
            f'<td class="num" data-h="Public picks">{_t(count_en)}</td></tr>'
        )
    return (
        '<table class="stack"><thead><tr>'
        f'<th scope="col">{_t("Date")}</th><th scope="col">{_t("Cadence")}</th>'
        f'<th scope="col" class="num">{_t("Public picks")}</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def _no_reports_panel() -> str:
    return (
        '<section class="panel" aria-labelledby="latest-h">'
        f'<div class="panel-head"><h2 id="latest-h">{_t("No reports published yet")}</h2></div>'
        f'<div class="panel-body"><p class="muted" style="margin:0">{_t("Research reports will appear here once published. There are no conclusions, dates or input statuses to show.")}</p></div>'
        "</section>"
    )


def render_index_html(reports: list[dict[str, Any]], *, now: dt.datetime | None = None) -> str:
    sorted_reports = sorted(reports, key=lambda item: item["as_of"], reverse=True)
    reference_now = now or dt.datetime.now(dt.UTC)
    latest = next((item for item in sorted_reports if not is_report_expired(item, now=reference_now)), None)
    if latest is None and sorted_reports:
        latest = sorted_reports[0]
    banner = ""
    if latest is None:
        main = _no_reports_panel()
    else:
        latest_filename = report_filename(latest)
        expired = is_report_expired(latest, now=reference_now)
        expires_text = str(latest.get("expires_at") or "").strip()
        if expires_text:
            # The published state is visible without scripting; the client clock owns the flip.
            live, gone = ("", " hidden") if not expired else (" hidden", "")
            expires_day = expires_text[:10]
            status = (
                _status_badge("b-ok", "Current", f" data-when-current{live}")
                + _status_badge("b-warn", "Expired", f" data-when-expired{gone}")
            )
            overline = (
                f'<span data-when-current{live}>{_t("Latest publication")}</span>'
                f'<span data-when-expired{gone}>{_t("Most recent · expired")}</span>'
            )
            banner = (
                f'<div class="notice n-warn" role="note" data-when-expired{gone}>'
                f'<p><strong>{_t("No current report is available.")}</strong></p>'
                f'<p>{_t(f"The most recent report is shown below. It expired on {expires_day} and is kept for reference only; it is no longer a current public conclusion.")}</p></div>'
            )
        else:
            status = _status_badge("b-unk", "Latest · expiry not recorded")
            overline = _t("Latest publication")
            banner = ""
        as_of = str(latest.get("as_of", ""))
        main = f"""
        <section class="panel" id="latest" aria-labelledby="latest-h">
          <div class="panel-head"><div>
            <p class="overline">{overline}</p>
            <h2 id="latest-h">{_cadence_html(latest)} review, <time datetime="{html.escape(as_of, quote=True)}">{html.escape(format_day(as_of))}</time></h2>
          </div></div>
          {_facts_strip(latest, status_html=status)}
          {render_index_horizons(latest)}
          {render_index_empty_conclusion(latest)}
          <div class="panel-body">{_check_summary(latest)}</div>
          <div class="actions"><a class="btn" href="{html.escape(latest_filename, quote=True)}">{_t("Read full report")}</a>
            <span class="small muted">{_t("Includes rationale, risks and input evidence")}</span></div>
        </section>
        """
    recent_reports = [item for item in sorted_reports if item is not latest][:INDEX_HISTORY_LIMIT]
    issue = _issue_block(latest, reports=sorted_reports) if latest is not None else ""
    if latest is not None and has_research_sections(latest):
        return _page_chrome(
            title="Advisory Research",
            current="latest",
            issue=issue,
            body=banner + _research_index_body(latest, recent_reports),
        )
    aside = f"""
      <aside class="panel recent" aria-labelledby="recent-h">
        <div class="panel-head"><h2 id="recent-h">{_t("Recent reports")}</h2></div>
        {_recent_table(recent_reports)}
        <div class="actions"><a class="btn btn-ghost" href="archive.html">{_t("View full archive")}</a></div>
      </aside>
    """
    intro = (
        f'<h1>{_t("Research conclusions by horizon")}</h1>'
        f'<p class="lead muted">{_t("Theme momentum, market confirmation and policy/news evidence, organised into research conclusions by horizon. All conclusions are non-personalised research output.")}</p>'
    )
    body = intro + banner + f'<div class="home-grid">{main}{aside}</div>'
    return _page_chrome(
        title="Advisory Research",
        current="latest",
        body=body,
        issue=issue,
        provenance=_provenance_strip(latest) if latest is not None else "",
    )


def _published_picks(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Final public picks; the single source for every pick count and symbol list."""
    decisions = report.get("final_decisions")
    picks = decisions.get("recommendations", []) if isinstance(decisions, dict) else [
        item for item in report.get("recommendations", []) if item.get("rating") == "recommend"
    ]
    return [pick for pick in picks if isinstance(pick, dict)]


def render_archive_card(report: dict[str, Any]) -> str:
    as_of = str(report.get("as_of", ""))
    filename = report_filename(report)
    # Not summary.top_recommended_symbols: a stale summary must not advertise picks
    # that the report page itself does not publish.
    top_symbols = [
        str(pick.get("symbol")) for pick in _published_picks(report)[:5] if pick.get("symbol")
    ]
    symbols_html = "".join(_sym(symbol) for symbol in top_symbols) or _t("No recommendation")
    return (
        f'<tr class="archive-card"><td data-h="Date">'
        f'<a class="mono" href="{html.escape(filename, quote=True)}">'
        f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(format_day(as_of))}</time></a></td>'
        f'<td data-h="Cadence">{_cadence_html(report)}</td>'
        f'<td data-h="Main signals">{_theme_cell(report)}</td>'
        f'<td data-h="Recommended symbols">{symbols_html}</td>'
        f'<td data-h="By horizon">{render_horizon_snapshot(report, linked=True)}</td></tr>'
    )


def _archive_sidebar() -> str:
    return (
        '<aside class="panel archive-sidebar" aria-labelledby="archive-side-h">'
        f'<h2 id="archive-side-h">{_t("Archive")}</h2>'
        "<ul>"
        f'<li><a href="index.html">{_t("Latest report")}</a></li>'
        f'<li><a href="feed.xml">{_t("RSS feed")}</a></li>'
        f'<li><a href="{html.escape(METHOD_DOC_URL, quote=True)}">{_t("Method")}</a></li>'
        "</ul></aside>"
    )


def render_archive_html(reports: list[dict[str, Any]]) -> str:
    sorted_reports = sorted(reports, key=lambda item: item["as_of"], reverse=True)
    intro = (
        f'<h1>{_t("Archive")}</h1>'
        f'<p class="lead muted">{_t("All published reports by month, newest first. Months without reports are not shown.")}</p>'
    )
    if not sorted_reports:
        body = intro + (
            '<div class="archive-layout"><div>'
            '<section class="panel section"><div class="panel-body">'
            f'<h2>{_t("No reports yet")}</h2>'
            f'<p class="muted" style="margin:6px 0 0">{_t("Reports will be listed here by month once published.")}</p>'
            f"</div></section></div>{_archive_sidebar()}</div>"
        )
        return _page_chrome(
            title="Archive - Advisory Research",
            current="archive",
            body=body,
        )
    groups: dict[str, list[dict[str, Any]]] = {}
    for report in sorted_reports:
        key = str(report.get("as_of", ""))[:7] or "unknown"
        groups.setdefault(key, []).append(report)

    sections = []
    for key, group_reports in groups.items():
        year, _, month = key.partition("-")
        month_number = int(month) if month.isdigit() else 0
        if 1 <= month_number <= 12:
            month_title = _t(f"{_MONTHS_EN[month_number - 1]} {year}")
        else:
            month_title = html.escape(key)
        count = len(group_reports)
        count_en = "1 report" if count == 1 else f"{count} reports"
        rows = "".join(render_archive_card(report) for report in group_reports)
        anchor = html.escape(key, quote=True)
        sections.append(
            f'<section class="month" aria-labelledby="m-{anchor}">'
            f'<h2 id="m-{anchor}">{month_title} '
            f'<span class="count">{_t(count_en)}</span></h2>'
            '<div class="panel"><table class="stack arch"><thead><tr>'
            f'<th scope="col">{_t("Date")}</th><th scope="col">{_t("Cadence")}</th>'
            f'<th scope="col">{_t("Main signals")}</th>'
            f'<th scope="col">{_t("Recommended symbols")}</th>'
            f'<th scope="col">{_t("By horizon")}</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div></section>'
        )
    total = len(sorted_reports)
    body = (
        intro
        + f'<p class="small muted">{_t(f"{total} reports")}</p>'
        + f'<div class="archive-layout"><div>{"".join(sections)}</div>{_archive_sidebar()}</div>'
    )
    return _page_chrome(
        title="Archive - Advisory Research",
        current="archive",
        body=body,
    )


def render_reports_index_json(reports: list[dict[str, Any]]) -> str:
    items = []
    for report in sorted(reports, key=lambda item: item["as_of"], reverse=True):
        as_of = str(report.get("as_of", ""))
        picks = _published_picks(report)
        horizon_counts = {
            horizon: sum(pick.get("primary_horizon") == horizon for pick in picks)
            for horizon in ("short", "medium", "long")
        }
        items.append(
            {
                "as_of": as_of,
                "cadence": str(report.get("cadence", "")),
                "html": report_filename(report),
                "json": f"advisory_report_{as_of}.json",
                "recommendation_count": len(picks),
                "horizon_counts": horizon_counts,
            }
        )
    return json.dumps({"schema_version": 1, "reports": items}, ensure_ascii=False, indent=2) + "\n"


def render_feed_xml(reports: list[dict[str, Any]], *, site_url: str, feed_title: str) -> str:
    channel = ET.Element("channel")
    ET.SubElement(channel, "title").text = feed_title
    ET.SubElement(channel, "link").text = site_url
    ET.SubElement(channel, "description").text = "Weekly sector ETF and large-cap stock momentum screens. Research only, not investment advice, not a trading instruction."
    for report in sorted(reports, key=lambda item: item["as_of"], reverse=True)[:RSS_ITEM_LIMIT]:
        filename = report_filename(report)
        link = f"{site_url.rstrip('/')}/{quote(filename)}"
        item = ET.SubElement(channel, "item")
        research = has_research_sections(report)
        ET.SubElement(item, "title").text = f"{report['as_of']} {cadence_label(report)} research screens"
        ET.SubElement(item, "link").text = link
        ET.SubElement(item, "guid").text = link
        ET.SubElement(item, "pubDate").text = format_datetime(report["generated_at"])
        if research:
            sections = report["research_sections"]
            watch = ", ".join(sections["etf_section"]["watchlist"]) or "none"
            ET.SubElement(item, "description").text = (
                f"Sector ETF screen watchlist: {watch}. Data as of {sections.get('data_as_of') or 'unknown'}. "
                f"{DISCLAIMER}."
            )
            continue
        top_symbols = ", ".join(report["summary"].get("top_recommended_symbols", []))
        top_themes = format_theme_ids(report["summary"].get("top_theme_ids", []))
        ET.SubElement(item, "description").text = (
            f"Main signals: {top_themes}. System conclusions: {top_symbols or 'None'}. "
            "Research output only; no orders, position sizes or account-level advice."
        )
    rss = ET.Element("rss", {"version": "2.0"})
    rss.append(channel)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")
