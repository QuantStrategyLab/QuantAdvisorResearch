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


def _stock_rows(section: dict[str, Any]) -> list[list[str]]:
    return [
        [
            str(item["ticker"]),
            str(item["name"]),
            _pct(item.get("tsmom_12m")),
            _pct(item.get("relative_to_spy_12m")),
            f"#{item['rank']}" if item.get("rank") else STATUS_TEXT.get(str(item.get("rank_status")), "not ranked"),
        ]
        for item in section["entries"]
    ]


ETF_HEADER = ["Ticker", "Sector", "12M return", "Primary rank", "Residual score", "Shadow rank"]
STOCK_HEADER = ["Ticker", "Name", "12M return", "Vs SPY", "Rank"]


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
    blocks = [("etf_section", ETF_HEADER, _etf_rows), ("stock_section", STOCK_HEADER, _stock_rows)]
    for key, header, rows_fn in blocks:
        section = sections.get(key)
        if not section:
            continue
        out += ["", f"## {section['title']}", ""]
        watch = ", ".join(section["watchlist"]) or "none"
        out.append(f"Screen watchlist (positive full-lookback trend, highest first): {watch}")
        missing = ", ".join(section["insufficient_history_tickers"]) or "none"
        out += [f"Insufficient history, not ranked: {missing}", ""]
        out.append("| " + " | ".join(header) + " |")
        out.append("|" + "---|" * len(header))
        out += ["| " + " | ".join(row) + " |" for row in rows_fn(section)]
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
    blocks = [("etf_section", ETF_HEADER, _etf_rows), ("stock_section", STOCK_HEADER, _stock_rows)]
    for key, header, rows_fn in blocks:
        section = sections.get(key)
        if not section:
            continue
        watch = ", ".join(section["watchlist"]) or "none"
        missing = ", ".join(section["insufficient_history_tickers"]) or "none"
        parts.append(
            f'<section class="panel section" id="{key}"><div class="panel-head"><h2>{html.escape(section["title"])}</h2></div>'
            f'<div class="panel-body"><p>Screen watchlist: {html.escape(watch)}</p>'
            f"<p>Insufficient history, not ranked: {html.escape(missing)}</p>"
            f"{_table_html(header, rows_fn(section))}</div></section>"
        )
    parts.append(
        '<section class="panel section" id="method-quality"><div class="panel-head"><h2>Method and data quality</h2></div>'
        f'<div class="panel-body">{_list_html(_method_lines(sections) + _degradation_lines(sections))}'
        f'<p class="small muted">{html.escape(DISCLAIMER)}.</p></div></section>'
    )
    return "".join(parts)
