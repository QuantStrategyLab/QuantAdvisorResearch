"""How the site words the age of an issue. Display only; ``expires_at`` stays the data contract.

An issue expires seven days after it was built, and the next one comes from a Sunday schedule
that often starts late. For a few days after the expiry the latest issue is therefore only
"due to be replaced"; after that it is overdue. The page script applies the same rule with the
same constant, so a page that stays published keeps telling the truth.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from ._html_parts import _status_badge, _t
from .research_desk import format_day
from .time_contract import is_report_expired

ISSUE_GRACE_DAYS = 3

EXPIRY_SCRIPT_JS = """
  /* The static text always states the expiry instant; JS only adds the state. */
  function updateExpiry() {
    var now = Date.now();
    function show(name, on) {
      document.querySelectorAll("[data-when-" + name + "]").forEach(function (n) { n.hidden = !on; });
    }
    document.querySelectorAll("[data-expires]").forEach(function (el) {
      var exp = Date.parse(el.getAttribute("data-expires"));
      if (isNaN(exp)) return;
      var expired = now > exp;
      var overdue = now > exp + __GRACE_DAYS__ * 86400000;
      show("current", !expired);
      show("expired", expired);
      show("due", expired && !overdue);
      show("overdue", overdue);
    });
  }
  updateExpiry();
  window.setInterval(updateExpiry, 1000);
  document.addEventListener("visibilitychange", updateExpiry);
""".replace("__GRACE_DAYS__", str(ISSUE_GRACE_DAYS))


def issue_state(report: dict[str, Any], now: dt.datetime) -> str:
    """``current``, ``due`` (expired within the grace) or ``overdue``."""
    if not is_report_expired(report, now=now):
        return "current"
    in_grace = not is_report_expired(report, now=now - dt.timedelta(days=ISSUE_GRACE_DAYS))
    return "due" if in_grace else "overdue"


def latest_issue(reports: list[dict[str, Any]], now: dt.datetime) -> dict[str, Any] | None:
    """The issue the front page shows: the newest valid one, else the newest one.

    An old issue without a recorded expiry is not known to be valid, so it never replaces a newer one.
    """
    ordered = sorted(reports, key=lambda item: item["as_of"], reverse=True)
    valid = (item for item in ordered if item.get("expires_at") and not is_report_expired(item, now=now))
    return next(valid, ordered[0] if ordered else None)


def _when(name: str, state: str) -> str:
    """Script hook of one state, hidden unless the page is published in that state."""
    active = state != "current" if name == "expired" else state == name
    return f" data-when-{name}{'' if active else ' hidden'}"


def latest_issue_notice(report: dict[str, Any], state: str) -> str:
    """Notice on the newest issue: calm while the next one is due, a warning once it is overdue."""
    day = format_day(report.get("as_of"))
    due = "on Sunday" if report.get("cadence") == "weekly" else "soon"
    until = format_day(report.get("expires_at"))
    return (
        f'<div class="notice" role="note"{_when("due", state)}>'
        f'<p>{_t(f"This is the latest issue ({day}). The next one is due {due}.")}</p></div>'
        f'<div class="notice n-warn" role="note"{_when("overdue", state)}>'
        f'<p><strong>{_t("This issue is old, and the next one is overdue.")}</strong></p>'
        f'<p>{_t(f"The newest issue is from {day} and was valid until {until}. Do not read it as a view of the market today.")}</p></div>'
    )


def past_issue_notice(report: dict[str, Any], state: str) -> str:
    """Notice on the permanent copy of an issue that a newer one has replaced."""
    until = format_day(report.get("expires_at"))
    return (
        f'<div class="notice n-warn" role="note"{_when("expired", state)}>'
        f'<p><strong>{_t("This report has expired.")}</strong></p>'
        f'<p>{_t(f"It was valid until {until}. It is no longer a current public conclusion and is kept for reference only.")} '
        '<a href="index.html">See the latest report</a></p></div>'
    )


def latest_status_badges(state: str) -> str:
    return (
        _status_badge("b-ok", "Current", _when("current", state))
        + _status_badge("b-unk", "Latest issue, next one due", _when("due", state))
        + _status_badge("b-warn", "Old, next issue overdue", _when("overdue", state))
    )


def past_status_badges(state: str) -> str:
    return _status_badge("b-ok", "Current", _when("current", state)) + _status_badge(
        "b-warn", "Expired", _when("expired", state)
    )


def latest_overline(state: str) -> str:
    return (
        f'<span{_when("current", state)}>Latest publication</span>'
        f'<span{_when("due", state)}>Latest publication</span>'
        f'<span{_when("overdue", state)}>Most recent publication, out of date</span>'
    )
