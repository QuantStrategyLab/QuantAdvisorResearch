"""Markdown and shared text lines of the reading-only research sections; HTML lives in research_desk."""

from __future__ import annotations

from typing import Any

from .research_sections import DISCLAIMER

COSTS_NOTE = "Returns are price-based, ignore trading costs and taxes, and are not an executable result."
STATUS_TEXT = {
    "ranked": "ranked",
    "insufficient_history": "insufficient history (not ranked)",
    "no_data": "no data (not ranked)",
}


def _pct(value: Any) -> str:
    return f"{float(value) * 100:+.1f}%" if isinstance(value, (int, float)) and not isinstance(value, bool) else "n/a"


def _num(value: Any) -> str:
    return f"{float(value):.2f}" if isinstance(value, (int, float)) and not isinstance(value, bool) else "n/a"


def has_research_sections(report: dict[str, Any]) -> bool:
    return isinstance(report.get("research_sections"), dict)


def _etf_rows(section: dict[str, Any]) -> list[list[str]]:
    rows = []
    for item in section["entries"]:
        rank = item.get("tsmom_rank")
        shadow = item.get("residual_momentum_rank")
        rows.append(
            [
                str(item["ticker"]),
                str(item.get("sector") or ""),
                _pct(item.get("tsmom_12m")),
                f"#{rank}" if rank else STATUS_TEXT.get(str(item.get("rank_status")), "not ranked"),
                _num(item.get("residual_momentum_score")),
                f"#{shadow}" if shadow else "n/a",
            ]
        )
    return rows


ETF_HEADER = ["Ticker", "Sector", "12M return", "Primary rank", "Residual score", "Shadow rank"]


def _seen_text(item: dict[str, Any]) -> str:
    when = item.get("first_seen_at")
    if not when:
        return ""
    return f", first seen {when}" if item.get("factor") == "events" else f", computed {when}"


def _source_md(item: dict[str, Any]) -> str:
    url = item.get("source_url") or ""
    link = f"[{item['source_name']}]({url})" if url else str(item["source_name"])
    return f"{link}{_seen_text(item)}"


def _stock_markdown(section: dict[str, Any]) -> list[str]:
    pool = section["pool"]
    out = ["", f"## {section['title']}", "", f"Observations as of {section['as_of']} (data as of {section.get('data_as_of')}); "
           f"pool: {pool['source']} ({pool['size']} names). Not a buy list."]
    defense = section["breadth_defense"]
    out.append(f"Breadth defense: {defense['state']} (share above 200-day average: {defense.get('breadth')}).")
    feeds = section["feeds"]
    out.append(f"Event feeds: {feeds['total'] - feeds['failed']}/{feeds['total']} reachable; "
               f"{section['events_in_window']} events in the 90-day window.")
    for card in section["cards"]:
        out += ["", f"### {card['ticker']} - {card['name']} ({card['action_label']}, {card['horizon_label']}, "
                f"{card['horizon_window']})", f"Score {card['score']:.2f}; as of {card['as_of']}.", "", "Reasons:"]
        out += [f"- {r['text']} ({_source_md(r)})" for r in card["reasons"]]
        out.append("Risks:")
        out += [f"- {r['text']} ({_source_md(r)})" for r in card["risks"]]
    if not section["cards"]:
        out += ["", "No stock met the observation gates this period."]
    return out


def _time_lines(sections: dict[str, Any], published_at: str | None = None) -> list[str]:
    lines = [
        f"Data as of: {sections.get('data_as_of') or 'unknown'} (latest price bar)",
        f"Report period: {sections.get('report_as_of')}",
        f"Generated at: {sections.get('generated_at')}",
    ]
    if published_at:
        lines.append(f"Published at: {published_at}")
    return lines


def _degradation_lines(sections: dict[str, Any]) -> list[str]:
    degraded = sections.get("data_provenance", {}).get("degraded", [])
    if not degraded:
        return ["Data sources: all symbols loaded from the primary source."]
    lines = [f"Data sources: {len(degraded)} symbols were degraded."]
    lines += [
        f"{item['symbol']}: source={item['source']}, warning={item.get('warning') or 'none'}, "
        f"bars={item['bar_count']}, last bar={item.get('last_bar_date') or 'n/a'}"
        for item in degraded
    ]
    return lines


def _method_lines(sections: dict[str, Any]) -> list[str]:
    etf = sections["etf_section"]
    regime = etf.get("market_regime") or {}
    lines = [
        f"ETF screen: {etf.get('model_primary')} over {etf.get('lookback_days')} trading days with "
        f"{etf.get('model_shadow')} as a shadow comparison; benchmark {etf.get('benchmark')}.",
        "An instrument with fewer than the full lookback is marked insufficient and is not ranked.",
        f"Market regime: {regime.get('label', 'insufficient_data')}.",
        COSTS_NOTE,
    ]
    return lines


def render_research_markdown(report: dict[str, Any], *, published_at: str | None = None) -> str:
    sections = report["research_sections"]
    out = [f"# Quant Advisor Research - {report['as_of']}", "", f"> {DISCLAIMER}", ""]
    out += [f"- {line}" for line in _time_lines(sections, published_at)]
    etf = sections["etf_section"]
    out += ["", f"## {etf['title']}", ""]
    out.append(f"Screen watchlist (positive full-lookback trend, highest first): {', '.join(etf['watchlist']) or 'none'}")
    out += [f"Insufficient history, not ranked: {', '.join(etf['insufficient_history_tickers']) or 'none'}", ""]
    out.append("| " + " | ".join(ETF_HEADER) + " |")
    out.append("|" + "---|" * len(ETF_HEADER))
    out += ["| " + " | ".join(row) + " |" for row in _etf_rows(etf)]
    if sections.get("stock_section"):
        out += _stock_markdown(sections["stock_section"])
    out += ["", "## Method and data quality", ""]
    out += [f"- {line}" for line in _method_lines(sections) + _degradation_lines(sections)]
    out += ["", f"{DISCLAIMER}.", ""]
    return "\n".join(out)
