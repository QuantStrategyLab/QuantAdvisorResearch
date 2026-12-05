"""Explain an empty final-recommendation list in one plain line.

The notification and the public site render the same explanation so the two
channels cannot drift.  This module only reads fields that already exist in a
report; it never changes the recommendation gate, scoring or thresholds.

The public line is deliberately conservative:

* "empty" is decided from ``final_decisions.recommendations`` only, never from
  what a horizon column happens to display;
* "all candidates stayed below the gate" is claimed only when the input checks
  and freshness evidence are complete *and* every horizon carries ranking
  evidence; otherwise the line says the result is not a below-gate conclusion;
* degraded inputs are the union of ``input_checks`` and ``freshness``, with an
  invalid freshness entry taking priority over an ``available`` check;
* only mapped display names are published; unknown check names are reduced to a
  count under a generic "other inputs" label.
"""

from __future__ import annotations

from typing import Any

HORIZONS = ("short", "medium", "long")

_INPUT_LABELS = {
    "political_events": ("政策事件", "political events"),
    "political_watchlist": ("政策观察名单", "political watchlist"),
    "ai_signal": ("AI 信号", "AI signal"),
    "theme_momentum": ("主题动量", "theme momentum"),
    "market_confirmation": ("市场确认", "market confirmation"),
}

_REQUIRED_INPUT_CHECKS = frozenset(_INPUT_LABELS)

_STATUS_LABELS = {
    "missing": ("缺失", "missing"),
    "stale": ("过期", "stale"),
    "invalid": ("无效", "invalid"),
    "unknown": ("未知", "unknown"),
    "unverified": ("未核验", "unverified"),
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def final_decisions_recorded(report: dict[str, Any]) -> bool:
    """Whether the report records a final list, including an explicit empty one."""

    decisions = report.get("final_decisions")
    return isinstance(decisions, dict) and isinstance(decisions.get("recommendations"), list)


def final_recommendations(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the canonical final recommendation list, never a horizon view."""

    if not final_decisions_recorded(report):
        return []
    picks = report["final_decisions"]["recommendations"]
    return [pick for pick in picks if isinstance(pick, dict)]


def has_final_recommendations(report: dict[str, Any]) -> bool:
    return bool(final_recommendations(report))


def input_checks_all_available(report: dict[str, Any]) -> bool:
    """Only a recorded, complete and fully available check table proves completeness."""

    checks = report.get("input_checks")
    if not isinstance(checks, list) or not checks:
        return False
    if not all(isinstance(item, dict) and item.get("status") == "available" for item in checks):
        return False
    return _REQUIRED_INPUT_CHECKS <= {item.get("name") for item in checks}


def inputs_verified(report: dict[str, Any]) -> bool:
    """Whether both recorded context freshness and the check table are clean.

    This mirrors the report page's completeness predicate so the caveat and the
    one-line reason cannot disagree.  Missing legacy/unknown freshness or input
    checks never prove a complete set of inputs.
    """

    summary = report.get("summary")
    warnings = summary.get("data_quality_warnings") if isinstance(summary, dict) else None
    freshness = report.get("freshness")
    return (
        isinstance(freshness, dict)
        and not warnings
        and all(
            isinstance(freshness.get(name), dict)
            and freshness[name].get("present") is True
            and freshness[name].get("valid") is True
            and freshness[name].get("reason") == "fresh"
            for name in ("ai_signal", "theme_momentum")
        )
        and input_checks_all_available(report)
    )


def threshold_unmet(report: dict[str, Any], horizon: str) -> bool:
    """Whether a horizon has recorded ranking evidence and no recommending pick."""

    decisions = report.get("final_decisions")
    rankings = decisions.get("horizon_rankings") if isinstance(decisions, dict) else None
    candidates = rankings.get(horizon) if isinstance(rankings, dict) else None
    return (
        inputs_verified(report)
        and isinstance(candidates, list)
        and bool(candidates)
        and all(
            isinstance(item, dict) and item.get("action") in {"watch", "skip"}
            for item in candidates
        )
    )


def ranking_evidence_complete(report: dict[str, Any]) -> bool:
    """Whether every horizon carries the ranking evidence the page relies on."""

    return all(threshold_unmet(report, horizon) for horizon in HORIZONS)


def _candidate_count(report: dict[str, Any]) -> int | None:
    """Return the recorded final-gate candidate count, or ``None``.

    ``final_decisions.candidate_count`` is written by the producer and counts
    the union of base candidates and theme-only candidates before any public
    top-N truncation.  Older reports may only carry
    ``summary.candidate_universe_count`` (which predates theme-only candidates),
    so that is the next fallback.  When neither is recorded the count is
    omitted; the display-layer base list is truncated to ``max_candidates`` and
    would understate the gate set, so it is never used as a fallback.
    """

    decisions = report.get("final_decisions")
    if isinstance(decisions, dict) and _is_count(decisions.get("candidate_count")):
        return decisions["candidate_count"]
    summary = report.get("summary")
    if isinstance(summary, dict) and _is_count(summary.get("candidate_universe_count")):
        return summary["candidate_universe_count"]
    return None


def _top_score_and_threshold(report: dict[str, Any]) -> tuple[float | None, float | None]:
    decisions = report.get("final_decisions")
    summary = decisions.get("horizon_summary") if isinstance(decisions, dict) else None
    if not isinstance(summary, dict):
        return None, None
    best_score: float | None = None
    best_threshold: float | None = None
    for horizon in HORIZONS:
        entry = summary.get(horizon)
        if not isinstance(entry, dict):
            continue
        score = entry.get("max_score")
        if not _is_number(score):
            continue
        if best_score is None or float(score) > best_score:
            best_score = float(score)
            threshold = entry.get("threshold")
            best_threshold = float(threshold) if _is_number(threshold) else None
    return best_score, best_threshold


def all_scores_below_threshold(report: dict[str, Any]) -> bool:
    """True only when every recorded horizon maximum is below its own gate."""

    decisions = report.get("final_decisions")
    summary = decisions.get("horizon_summary") if isinstance(decisions, dict) else None
    if not isinstance(summary, dict):
        return False
    for horizon in HORIZONS:
        entry = summary.get(horizon)
        if not isinstance(entry, dict):
            return False
        score = entry.get("max_score")
        threshold = entry.get("threshold")
        if not _is_number(score) or not _is_number(threshold) or float(score) >= float(threshold):
            return False
    return True


def _freshness_status(item: dict[str, Any]) -> str:
    reason = str(item.get("reason", ""))
    if item.get("present") is False and reason in {"not_provided", "missing"}:
        return "missing"
    if "stale" in reason or "expired" in reason:
        return "stale"
    return "invalid"


def _degraded_inputs(report: dict[str, Any]) -> tuple[list[dict[str, str]], int, bool]:
    """Return mapped degraded inputs, the unknown-name count, and whether recorded.

    Freshness invalid flags win over ``available`` checks for the same input.
    Unknown names are counted, never published, because an upstream check name
    may be an internal resource identifier.
    """

    raw: dict[str, str] = {}
    inputs_recorded = False

    checks = report.get("input_checks")
    if isinstance(checks, list) and checks:
        inputs_recorded = True
        for item in checks:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            status = str(item.get("status", "unknown")).strip()
            if not name or status == "available" or name in raw:
                continue
            raw[name] = status if status in _STATUS_LABELS else "unknown"

    freshness = report.get("freshness")
    if isinstance(freshness, dict):
        inputs_recorded = True
        for name in ("ai_signal", "theme_momentum"):
            item = freshness.get(name)
            if not isinstance(item, dict) or item.get("valid") is True:
                continue
            # Freshness invalid wins over an "available" check (which is not
            # stored here).  Keep a more specific existing degraded status.
            if name in raw:
                continue
            raw[name] = _freshness_status(item)

    known = []
    other_count = 0
    for name, status in raw.items():
        if name in _INPUT_LABELS:
            known.append({"name": name, "status": status})
        else:
            other_count += 1
    return known, other_count, inputs_recorded


def empty_recommendation_facts(report: dict[str, Any]) -> dict[str, Any]:
    """Return the facts behind an empty final-recommendation list.

    ``degraded_inputs`` contains only mapped input names and statuses and never
    the underlying diagnostic detail or an unmapped check name.
    """

    degraded, other_count, inputs_recorded = _degraded_inputs(report)
    top_score, top_threshold = _top_score_and_threshold(report)
    return {
        "candidate_count": _candidate_count(report),
        "top_score": top_score,
        "top_threshold": top_threshold,
        "degraded_inputs": degraded,
        "other_degraded_input_count": other_count,
        "inputs_recorded": inputs_recorded,
        "inputs_verified": inputs_verified(report),
        "ranking_evidence_complete": ranking_evidence_complete(report),
        "all_scores_below_threshold": all_scores_below_threshold(report),
    }


def _locale(value: str | None) -> str:
    return "zh" if str(value or "zh").strip().lower().replace("_", "-").startswith("zh") else "en"


def _degraded_text(facts: dict[str, Any], *, lang: str) -> str:
    index = 0 if lang == "zh" else 1
    parts = []
    for item in facts["degraded_inputs"]:
        name = str(item.get("name", ""))
        status = str(item.get("status", "unknown"))
        label = _INPUT_LABELS.get(name)
        if label is None:
            continue
        status_label = _STATUS_LABELS.get(status, _STATUS_LABELS["unknown"])[index]
        parts.append(f"{label[index]}{status_label}" if lang == "zh" else f"{label[index]} {status_label}")
    other_count = facts.get("other_degraded_input_count", 0)
    if other_count:
        parts.append(f"其他输入（{other_count} 项）" if lang == "zh" else f"other inputs ({other_count})")
    return ("、" if lang == "zh" else ", ").join(parts)


def _score_texts(score: float, threshold: float | None) -> tuple[str, str | None]:
    """Format score and gate with enough precision to keep a sub-gate gap visible."""

    precision = 3
    if threshold is not None:
        while precision < 8 and f"{score:.{precision}f}" == f"{threshold:.{precision}f}":
            precision += 1
    return f"{score:.{precision}f}", f"{threshold:.{precision}f}" if threshold is not None else None


def _detail_zh(facts: dict[str, Any]) -> str:
    score = facts["top_score"]
    threshold = facts["top_threshold"]
    if score is not None and threshold is not None:
        score_text, threshold_text = _score_texts(score, threshold)
        return f"最高 {score_text} / 门槛 {threshold_text}"
    if score is not None:
        score_text, _ = _score_texts(score, None)
        return f"最高 {score_text}（门槛未记录）"
    return "最高分未记录"


def _detail_en(facts: dict[str, Any]) -> str:
    score = facts["top_score"]
    threshold = facts["top_threshold"]
    if score is not None and threshold is not None:
        score_text, threshold_text = _score_texts(score, threshold)
        return f"top {score_text} / gate {threshold_text}"
    if score is not None:
        score_text, _ = _score_texts(score, None)
        return f"top {score_text} (gate not recorded)"
    return "top score not recorded"


def _format_reason_zh(facts: dict[str, Any]) -> str:
    count = facts["candidate_count"]
    detail = _detail_zh(facts)
    scored = f"{count} 个候选已评分" if count is not None else "候选数未记录"
    degraded = _degraded_text(facts, lang="zh")

    if not facts["inputs_verified"]:
        head = f"输入降级（{degraded}）" if degraded else "输入状态不完整或未核验"
        return f"{head}；{scored}，本期结果不作“未达门槛”解读（{detail}）"
    if not facts["ranking_evidence_complete"]:
        return f"输入已核验完整，但排名证据不足；{scored}，本期结果不作“未达门槛”解读（{detail}）"

    if count is None:
        prefix = "候选数未记录"
    elif facts["all_scores_below_threshold"]:
        prefix = f"{count} 个候选均未过门槛"
    else:
        prefix = f"{count} 个候选均未进入推荐"
    return f"{prefix}（{detail}）"


def _format_reason_en(facts: dict[str, Any]) -> str:
    count = facts["candidate_count"]
    detail = _detail_en(facts)
    scored = f"{count} candidates scored" if count is not None else "candidate count not recorded"
    degraded = _degraded_text(facts, lang="en")

    if not facts["inputs_verified"]:
        head = f"degraded inputs ({degraded})" if degraded else "input status is incomplete or unverified"
        return f"{head}; {scored}; this result is not evidence that signals failed the gate ({detail})"
    if not facts["ranking_evidence_complete"]:
        return (
            "inputs were verified complete, but ranking evidence is incomplete; "
            f"{scored}; this result is not evidence that signals failed the gate ({detail})"
        )

    if count is None:
        prefix = "candidate count not recorded"
    elif facts["all_scores_below_threshold"]:
        prefix = f"{count} candidates screened; all remained below the gate"
    else:
        prefix = f"{count} candidates screened; none entered the recommendation list"
    return f"{prefix} ({detail})"


def _format_standalone_sector_etf_empty_reason(report: dict[str, Any], *, lang: str) -> str | None:
    summary = report.get("summary")
    sector_momentum = report.get("sector_momentum")
    if not (isinstance(summary, dict) and summary.get("source_mode") == "standalone_sector_etf"):
        return None
    if not isinstance(sector_momentum, dict):
        return None
    eligible = int(sector_momentum.get("eligible_universe_count") or 0)
    universe_size = int(sector_momentum.get("universe_size") or 0)
    regime = sector_momentum.get("market_regime") or {}
    regime_label = str(regime.get("label") or "insufficient_data")
    if eligible == 0 or regime_label == "insufficient_data":
        if lang == "zh":
            return f"行业 ETF 或 SPY 历史行情不足（已覆盖 {eligible}/{universe_size} 个行业，市场状态 {regime_label}），本期结果不作“全行业负趋势”解读"
        return (
            f"US sector ETF or SPY price history is insufficient ({eligible}/{universe_size} sectors priced, "
            f"regime {regime_label}); this result is not a negative-trend conclusion"
        )
    if lang == "zh":
        return f"全部 {eligible} 个美股行业 ETF 的 12 个月 TSMOM 均为负趋势（防守姿态，SPY 市场状态 {regime_label}）"
    return (
        f"all {eligible} US sector ETFs are in negative 12-month TSMOM trend "
        f"(defensive posture; SPY regime {regime_label})"
    )


def format_empty_recommendation_reason(report: dict[str, Any], *, lang: str | None = "zh") -> str:
    """Format the reason without the "no recommendation" prefix.

    Returns an empty string when the report does not record a final list: an
    absent ``final_decisions`` is not evidence that candidates were scored.
    """

    if not final_decisions_recorded(report):
        return ""
    locale = _locale(lang)
    standalone_reason = _format_standalone_sector_etf_empty_reason(report, lang=locale)
    if standalone_reason is not None:
        return standalone_reason
    facts = empty_recommendation_facts(report)
    return _format_reason_zh(facts) if locale == "zh" else _format_reason_en(facts)


def format_empty_recommendation_line(report: dict[str, Any], *, lang: str | None = "zh") -> str:
    """Format the complete one-line explanation used by every channel."""

    if not final_decisions_recorded(report):
        # Preserve the legacy one-line status when the final list is unrecorded;
        # never invent a candidate count for a report without final decisions.
        return "本期推荐：暂无" if _locale(lang) == "zh" else "Recommendations: none for this period"
    reason = format_empty_recommendation_reason(report, lang=lang)
    if _locale(lang) == "zh":
        return f"本期推荐：暂无 — {reason}"
    return f"Recommendations: none for this period — {reason}"
