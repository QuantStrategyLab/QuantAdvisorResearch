"""Small HTML building blocks shared by the site renderers."""

from __future__ import annotations

import datetime as dt
import html
import re
from typing import Any

_STATUS_BADGES = {
    "available": ("b-ok", "Available"),
    "missing": ("b-bad", "Missing"),
    "stale": ("b-warn", "Stale"),
    "invalid": ("b-bad", "Invalid / unavailable"),
    "unknown": ("b-unk", "Unknown"),
    "unverified": ("b-info", "Unverified"),
}


def slug(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return text or "report"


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
