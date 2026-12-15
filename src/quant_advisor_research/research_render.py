"""English-only rendering of the reading-only research sections (Markdown and HTML)."""

from __future__ import annotations

import html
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


def _stock_html(section: dict[str, Any]) -> str:
    def link(item: dict[str, Any]) -> str:
        name = html.escape(str(item["source_name"]))
        url = str(item.get("source_url") or "")
        anchor = f'<a href="{html.escape(url, quote=True)}" rel="noopener">{name}</a>' if url.startswith("https://") else name
        return f"{anchor}{html.escape(_seen_text(item))}"

    cards = []
    for card in section["cards"]:
        reasons = "".join(f"<li>{html.escape(r['text'])} <span class=\"small muted\">({link(r)})</span></li>" for r in card["reasons"])
        risks = "".join(f"<li>{html.escape(r['text'])} <span class=\"small muted\">({link(r)})</span></li>" for r in card["risks"])
        cards.append(
            f'<article class="pick"><h3>{html.escape(card["ticker"])} - {html.escape(card["name"])}</h3>'
            f'<p class="small muted">{html.escape(card["action_label"])} | {html.escape(card["horizon_label"])} '
            f'({html.escape(card["horizon_window"])}) | score {card["score"]:.2f} | as of {html.escape(card["as_of"])}</p>'
            f"<p><strong>Reasons</strong></p><ul>{reasons}</ul><p><strong>Risks</strong></p><ul>{risks}</ul></article>"
        )
    pool, defense, feeds = section["pool"], section["breadth_defense"], section["feeds"]
    intro = (
        f"Observations as of {section['as_of']} (data as of {section.get('data_as_of')}); pool: {pool['source']} "
        f"({pool['size']} names). Not a buy list. Breadth defense: {defense['state']}. "
        f"Event feeds reachable: {feeds['total'] - feeds['failed']}/{feeds['total']}."
    )
    body = "".join(cards) or "<p>No stock met the observation gates this period.</p>"
    return (
        f'<section class="panel section" id="stock_section"><div class="panel-head"><h2>{html.escape(section["title"])}</h2></div>'
        f'<div class="panel-body"><p>{html.escape(intro)}</p>{body}</div></section>'
    )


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


def _table_html(header: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(cell)}</th>" for cell in header)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<table class="data"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _list_html(lines: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{html.escape(line)}</li>" for line in lines) + "</ul>"


def render_research_html(report: dict[str, Any], *, published_at: str | None = None) -> str:
    sections = report["research_sections"]
    parts = [
        '<section class="panel section" id="research-sections"><div class="panel-body">',
        f'<p class="lead"><strong>{html.escape(DISCLAIMER)}.</strong></p>',
        _list_html(_time_lines(sections, published_at)),
        "</div></section>",
    ]
    etf = sections["etf_section"]
    watch = ", ".join(etf["watchlist"]) or "none"
    missing = ", ".join(etf["insufficient_history_tickers"]) or "none"
    parts.append(
        f'<section class="panel section" id="etf_section"><div class="panel-head"><h2>{html.escape(etf["title"])}</h2></div>'
        f'<div class="panel-body"><p>Screen watchlist: {html.escape(watch)}</p>'
        f"<p>Insufficient history, not ranked: {html.escape(missing)}</p>"
        f"{_table_html(ETF_HEADER, _etf_rows(etf))}</div></section>"
    )
    if sections.get("stock_section"):
        parts.append(_stock_html(sections["stock_section"]))
    parts.append(
        '<section class="panel section" id="method-quality"><div class="panel-head"><h2>Method and data quality</h2></div>'
        f'<div class="panel-body">{_list_html(_method_lines(sections) + _degradation_lines(sections))}'
        f'<p class="small muted">{html.escape(DISCLAIMER)}.</p></div></section>'
    )
    return "".join(parts)
