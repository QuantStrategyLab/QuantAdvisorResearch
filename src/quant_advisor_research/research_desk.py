"""HTML of the weekly research desk: lead, sector comparison, stock table and data notes.

Every sentence is assembled from recorded report fields by the fixed rules below.
Numbers in the stock table are read back from the reason and risk texts written by
``stock_section``; a figure that is not recorded is shown as ``n/a``, never inferred.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from typing import Any

from .research_render import COSTS_NOTE, _degradation_lines, _etf_rows, _method_lines, _time_lines
from .research_sections import DISCLAIMER

# A gap this wide between the two rankings is reported as a disagreement.
DISAGREEMENT_RANKS = 4
# Height of one ranking row, matching ``.rk`` in the stylesheet.
ROW_HEIGHT = 38
NO_FILING_TEXT = "No filing or official item"
HORIZONS = (("long", "Long term"), ("medium", "Medium term"), ("short", "Short term"))

_NUMBER_WORDS = (
    "no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
)
_ORDINAL_WORDS = (
    "", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth",
)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# Display name and the shorter form used on phones.
_SECTOR_NAMES = {
    "Information Technology": ("Technology", ""),
    "Communication Services": ("Communications", "Comms"),
    "Consumer Discretionary": ("Consumer discretionary", "Discretionary"),
    "Consumer Staples": ("Consumer staples", "Staples"),
    "Health Care": ("Health care", ""),
    "Real Estate": ("Real estate", ""),
}
_POOL_NAMES = {"curated_fallback": "Fallback list", "r1000_snapshot": "Russell 1000 snapshot"}
_PERCENT = r"([+-]\d+(?:\.\d+)?%|n/a)"
_NEWS_PREFIX = "News headline: "
# Column names of the sector table for screen readers, in the words of the visible chart.
_SECTOR_HEADER = ["Ticker", "Sector", "12-month return", "Main screen rank", "Second model score", "Second model rank"]
_NO_STOCKS_TEXT = "No stock passed the checks for the watchlist this period."


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def number_word(value: int) -> str:
    return _NUMBER_WORDS[value] if 0 <= value < len(_NUMBER_WORDS) else str(value)


def ordinal_word(value: int) -> str:
    if 0 < value < len(_ORDINAL_WORDS):
        return _ORDINAL_WORDS[value]
    suffix = "th" if 10 <= value % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def format_day(value: Any) -> str:
    """``2026-12-19`` as ``Dec 19, 2026``; anything unreadable is returned unchanged."""
    text = str(value or "").strip()
    try:
        day = dt.date.fromisoformat(text[:10])
    except ValueError:
        return text
    return f"{_MONTHS[day.month - 1]} {day.day}, {day.year}"


def format_minute(value: Any) -> str:
    text = str(value or "").strip()
    try:
        moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if len(text) <= 10:
        return format_day(text)
    if moment.tzinfo is not None:
        moment = moment.astimezone(dt.UTC)
    return f"{format_day(moment.date().isoformat())}, {moment:%H:%M} UTC"


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _signed(text: str) -> str:
    """A percentage cell value with a real minus sign."""
    return _e(text.replace("-", "−", 1) if text.startswith("-") else text)


def sector_names(entry: dict[str, Any]) -> tuple[str, str]:
    sector = str(entry.get("sector") or entry.get("ticker") or "")
    return _SECTOR_NAMES.get(sector, (sector, ""))


def ranked_entries(etf: dict[str, Any]) -> list[dict[str, Any]]:
    """Primary rank first, then unranked sectors by return, then those without a return."""

    def key(item: dict[str, Any]) -> tuple[int, float, str]:
        value = item.get("tsmom_12m")
        if item.get("tsmom_rank"):
            return (0, float(item["tsmom_rank"]), str(item["ticker"]))
        if is_number(value):
            return (1, -float(value), str(item["ticker"]))
        return (2, 0.0, str(item["ticker"]))

    return sorted(etf["entries"], key=key)


def desk_headline(sections: dict[str, Any]) -> str:
    entries = ranked_entries(sections["etf_section"])
    leader = entries[0] if entries and entries[0].get("tsmom_rank") else None
    if leader is None:
        return "No sector ETF has a positive full-year trend"
    base = f"{sector_names(leader)[0]} leads the sector screen"
    shadow = leader.get("residual_momentum_rank")
    if not shadow:
        return base
    if shadow == 1:
        return f"{base} on both models"
    joiner = "but" if shadow - 1 >= DISAGREEMENT_RANKS else "and"
    return f"{base}, {joiner} the second model ranks it {ordinal_word(int(shadow))}"


def _market_sentence(regime: dict[str, Any], breadth: Any) -> str:
    share = f"{breadth * 100:.0f}% of the stocks screened trade above" if is_number(breadth) else ""
    above = regime.get("above_sma200")
    if not isinstance(above, bool):
        return f"{share} their 200-day average." if share else ""
    trend = f"{regime.get('benchmark') or 'SPY'} is {'above' if above else 'below'} its 200-day average"
    return f"{trend}, and {share} theirs." if share else f"{trend}."


def _watchlist_sentence(cards: list[dict[str, Any]]) -> str:
    count = len(cards)
    if not count:
        return _NO_STOCKS_TEXT
    text = f"{number_word(count).capitalize()} {'stock is' if count == 1 else 'stocks are'} on the watchlist"
    evidence = "a filing or official item from the last 90 days"
    unfiled = sum(any(NO_FILING_TEXT in str(risk.get("text")) for risk in card["risks"]) for card in cards)
    if not unfiled:
        return f"{text}."
    if unfiled < count:
        return f"{text}; {number_word(unfiled)} of them {'lacks' if unfiled == 1 else 'lack'} {evidence}."
    return f"{text}, without {evidence}." if count == 1 else f"{text}, and none of them has {evidence}."


def desk_standfirst(sections: dict[str, Any]) -> str:
    stock = sections.get("stock_section") or {}
    breadth = (stock.get("breadth_defense") or {}).get("breadth")
    sentences = [_market_sentence(sections["etf_section"].get("market_regime") or {}, breadth)]
    if stock:
        sentences.append(_watchlist_sentence(stock.get("cards") or []))
    return " ".join(sentence for sentence in sentences if sentence)


def render_desk_lead(report: dict[str, Any], sentences: tuple[str, ...], aside_html: str) -> str:
    sections = report["research_sections"]
    opening = "".join(f"<p>{_e(sentence)}</p>" for sentence in sentences)
    return (
        f'<div class="desk-lead"><div><h1>{_e(desk_headline(sections))}</h1>'
        f'<div class="standfirst">{opening}</div>'
        f'<p class="desk-note">{_e(desk_standfirst(sections))}</p></div>{aside_html}</div>'
    )


def _rank_row(entry: dict[str, Any], rank: Any, hot: set[str]) -> str:
    full, short = sector_names(entry)
    css = "rk hot" if entry["ticker"] in hot else "rk"
    short_html = f'<span class="short">{_e(short)}</span>' if short else ""
    return f'<div class="{css}"><i>{_e(rank or "–")}</i><b>{_e(entry["ticker"])}</b>{short_html}<span class="full">{_e(full)}</span></div>'


def _hot_tickers(entries: list[dict[str, Any]]) -> set[str]:
    """The two model leaders, when the other model clearly disagrees with them."""
    position = {item["ticker"]: index for index, item in enumerate(entries, start=1)}
    hot = set()
    for item in entries:
        shadow = item.get("residual_momentum_rank")
        if not shadow or 1 not in (item.get("tsmom_rank"), shadow):
            continue
        if abs(position[item["ticker"]] - shadow) >= DISAGREEMENT_RANKS:
            hot.add(item["ticker"])
    return hot


def _data_table(header: list[str], rows: list[list[str]], caption: str) -> str:
    head = "".join(f'<th scope="col">{_e(cell)}</th>' for cell in header)
    body = "".join("<tr>" + "".join(f"<td>{_e(cell)}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        f'<div class="visually-hidden"><table><caption>{_e(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def _return_bars(entries: list[dict[str, Any]]) -> str:
    """One bar per sector on a shared scale; a sector without a return has no bar."""
    values = [float(item["tsmom_12m"]) for item in entries if is_number(item.get("tsmom_12m"))]
    high, low = max([0.0, *values]), min([0.0, *values])
    span = (high - low) or 1.0
    zero = -low / span * 100
    bars = []
    for item in entries:
        value = item.get("tsmom_12m")
        if not is_number(value):
            bars.append('<div class="rk bar"><em style="--e:0">n/a</em></div>')
            continue
        width = abs(float(value)) / span * 100
        left = zero - width if value < 0 else zero
        bar_css, text_css = (" class=down", " class=neg") if value < 0 else ("", "")
        bars.append(
            f'<div class="rk bar" style="--x:{left:.2f};--w:{width:.2f};--e:{max(left + width, zero):.2f}">'
            f"<u{bar_css}></u><em{text_css}>{_signed(f'{float(value) * 100:+.1f}%')}</em></div>"
        )
    return "".join(bars)


def _rank_lines(entries: list[dict[str, Any]], shadow_order: list[dict[str, Any]], hot: set[str]) -> str:
    """Lines joining each sector's place in both rankings; highlighted ones are drawn last, on top."""
    ranked = [(index, item) for index, item in enumerate(entries) if item.get("residual_momentum_rank")]
    ranked.sort(key=lambda pair: pair[1]["ticker"] in hot)
    paths = []
    for index, item in ranked:
        y1 = (index + 0.5) * ROW_HEIGHT
        y2 = (shadow_order.index(item) + 0.5) * ROW_HEIGHT
        css = ' class="hot"' if item["ticker"] in hot else ""
        paths.append(f'<path{css} d="M0 {y1:g}C80 {y1:g} 120 {y2:g} 200 {y2:g}"/>')
    return (
        f'<svg viewBox="0 0 200 {len(entries) * ROW_HEIGHT}" preserveAspectRatio="none">{"".join(paths)}</svg>'
    )


def _sector_notes(etf: dict[str, Any]) -> str:
    notes = [f"Screen watchlist: {', '.join(etf['watchlist']) or 'none'}."]
    if etf["insufficient_history_tickers"]:
        notes.append(f"Insufficient history, not ranked: {', '.join(etf['insufficient_history_tickers'])}.")
    if any(item.get("rank_status") == "ranked" and not item.get("tsmom_rank") for item in etf["entries"]):
        notes.append("The main screen gives no rank to a sector with a negative return.")
    return " ".join(notes)


def render_sector_section(etf: dict[str, Any]) -> str:
    entries = ranked_entries(etf)
    shadow_order = sorted(
        entries, key=lambda item: (item.get("residual_momentum_rank") or len(entries) + 1, str(item["ticker"]))
    )
    hot = _hot_tickers(entries)
    left_rows = "".join(_rank_row(item, item.get("tsmom_rank"), hot) for item in entries)
    right_rows = "".join(_rank_row(item, item.get("residual_momentum_rank"), hot) for item in shadow_order)
    second = "".join(
        f'<div class="rk"><i>{_e(item.get("residual_momentum_rank") or "–")}</i></div>' for item in entries
    )
    return (
        '<section class="desk" id="etf_section" aria-labelledby="etf-h"><div class="desk-head">'
        '<h2 id="etf-h">Sectors: two models compared</h2>'
        "<p>The main screen ranks sector ETFs by 12-month return. The second model strips out what the wider market "
        'explains. <span class="steep">A steep line means they disagree.</span></p></div>'
        f"{_data_table(_SECTOR_HEADER, _etf_rows(etf), 'Sector ETFs ranked by both models')}"
        '<div class="ranks" aria-hidden="true">'
        '<div class="ranks-key">Main screen</div><div class="ranks-key">12-month return</div>'
        '<div class="ranks-key lines"></div><div class="ranks-key other">Second model</div>'
        '<div class="ranks-key second">Second model</div>'
        f'<div class="first">{left_rows}</div><div>{_return_bars(entries)}</div>'
        f'<div class="lines">{_rank_lines(entries, shadow_order, hot)}</div>'
        f'<div class="other">{right_rows}</div><div class="second">{second}</div></div>'
        f'<p class="desk-note">{_e(_sector_notes(etf))}</p></section>'
    )


def card_metrics(card: dict[str, Any]) -> dict[str, str]:
    """Figures recorded in the reason texts of one stock card."""
    texts = " ".join(str(item.get("text") or "") for item in card["reasons"] if item.get("factor") != "events")
    patterns = {
        "vs_spy_20d": rf"versus SPY {_PERCENT} \(20d\)",
        "vs_spy_63d": rf"versus SPY {_PERCENT} \(20d\), {_PERCENT} \(63d\)",
        "momentum": rf"12-1 momentum {_PERCENT}",
        "gap": rf"gap to 200-day average {_PERCENT}",
        "volatility": r"63-day volatility (\d+%)",
    }
    found = {}
    for name, pattern in patterns.items():
        match = re.search(pattern, texts)
        found[name] = match.group(match.lastindex or 1) if match else "n/a"
    return found


def _watch_for(card: dict[str, Any]) -> str:
    notes = [] if card.get("action") == "leader" else [str(card.get("action_label") or "")]
    for risk in card["risks"]:
        text = str(risk.get("text") or "")
        if text.startswith("High volatility"):
            notes.append("high volatility")
        elif match := re.match(r"Deep drawdown: -(\d+%)", text):
            notes.append(f"down {match.group(1)} from peak")
        elif text.startswith("Trading below the 200-day average"):
            notes.append("below 200-day average")
    line = ", ".join(note for note in notes if note)
    return line[:1].upper() + line[1:]


def _linked(text: str, item: dict[str, Any]) -> str:
    url = str(item.get("source_url") or "")
    if not url.startswith("https://"):
        return _e(text)
    return f'<a href="{_e(url)}" rel="nofollow noopener noreferrer">{_e(text)}</a>'


def _source_line(items: list[dict[str, Any]], label: str) -> str:
    """Each distinct source once, with the span of times its items were first seen."""
    seen: dict[str, list[str]] = {}
    for item in items:
        times = seen.setdefault(str(item.get("source_name") or "Source not recorded"), [])
        if item.get("first_seen_at"):
            times.append(str(item["first_seen_at"]))
    parts = []
    for name, times in seen.items():
        if not times:
            parts.append(name)
            continue
        first, last = format_minute(min(times)), format_minute(max(times))
        parts.append(f"{name}, {label} {first}" + (f" to {last}" if last != first else ""))
    return "; ".join(parts)


def _plain_risk(text: str, section: dict[str, Any]) -> str:
    """Market breadth with its recorded figure; every other risk text is already plain."""
    if not text.startswith("Market breadth is weak"):
        return text.removeprefix("Negative item: ")
    breadth = (section.get("breadth_defense") or {}).get("breadth")
    if not is_number(breadth):
        return "Market breadth is weak."
    return f"Market breadth is weak: {breadth * 100:.0f}% of the stocks screened trade above their 200-day average."


def _figures_line(card: dict[str, Any], metrics: dict[str, str]) -> str:
    """The figures of the wide columns in words, because a phone hides those columns."""
    parts = [
        ("return over the 12 months to a month ago", metrics["momentum"]),
        ("price against its 200-day average", metrics["gap"]),
        ("63-day volatility at a yearly rate", metrics["volatility"]),
    ]
    facts = "; ".join(f"{label} {_signed(value)}" for label, value in parts if value != "n/a")
    return f"<p><b>{_e(card['name'])}</b>{': ' if facts else ''}{facts}.</p>"


def _stock_case(card: dict[str, Any], section: dict[str, Any], metrics: dict[str, str]) -> str:
    events = [item for item in card["reasons"] if item.get("factor") == "events"]
    computed = [item for item in card["reasons"] if item.get("factor") != "events"]
    news = "".join(
        f"<li>{_linked(str(item['text']).removeprefix(_NEWS_PREFIX), item)}</li>" for item in events
    ) or "<li>No event was collected for this stock.</li>"
    against = "".join(
        f"<li>{_linked(_plain_risk(str(item['text']), section), item)}</li>" for item in card["risks"]
    ) or "<li>No risk was recorded for this stock.</li>"
    details = "".join(f"<p>{_e(item['text'])}</p>" for item in computed)
    if computed:
        details += f"<p>Source: {_e(_source_line(computed, 'computed'))}.</p>"
    if events:
        details += f"<p>Headlines: {_e(_source_line(events, 'first seen'))}.</p>"
    if details:
        details = f"<details><summary>Calculation details and sources</summary>{details}</details>"
    label = f"{card['action_label']}, score {card['score']:.2f}, as of {format_day(card['as_of'])}."
    return (
        f'<div class="case-grid"><div><h3>In the news</h3><ul>{news}</ul></div>'
        f'<div><h3>Against it</h3><ul>{against}</ul></div>'
        f'<div class="case-numbers">{_figures_line(card, metrics)}<p>{_e(label)}</p>{details}</div></div>'
    )


def _stock_rows(card: dict[str, Any], section: dict[str, Any]) -> str:
    metrics = card_metrics(card)

    def cell(name: str, css: str = "") -> str:
        value = metrics[name]
        classes = " ".join(part for part in (css, "neg" if value.startswith("-") else "") if part)
        return f'<td{f" class={chr(34)}{classes}{chr(34)}" if classes else ""}>{_signed(value)}</td>'

    watch = _e(_watch_for(card))
    # Phones hide the last column, so the same text gets a line of its own there.
    watch_line = f'<tr class="watch-line narrow"><td colspan="8">Watch for: {watch}</td></tr>' if watch else ""
    row_id = "case-" + re.sub(r"[^A-Za-z0-9]+", "-", str(card["ticker"]))
    return (
        f'<tr class="stock"><th scope="row" class="l"><button type="button" aria-controls="{row_id}">{_e(card["ticker"])} '
        f'<span>{_e(card["name"])}</span></button></th><td>{card["score"]:.2f}</td>'
        f'{cell("vs_spy_20d")}{cell("vs_spy_63d")}{cell("momentum", "wide")}{cell("gap", "wide")}'
        f'{cell("volatility", "wide")}<td class="watch wide">{watch}</td></tr>{watch_line}'
        f'<tr class="case" id="{row_id}"><td colspan="8">{_stock_case(card, section, metrics)}</td></tr>'
    )


def render_stock_section(section: dict[str, Any]) -> str:
    cards = section["cards"]
    head = '<section class="desk" id="stock_section" aria-labelledby="stock-h"><div class="desk-head">'
    if not cards:
        return (
            f'{head}<h2 id="stock-h">No stocks on the watchlist</h2>'
            f"<p>{_NO_STOCKS_TEXT}</p></div></section>"
        )
    noun = "stock" if len(cards) == 1 else "stocks"
    groups = []
    for key, label in HORIZONS:
        # The builder already orders cards by action, score and ticker.
        members = [card for card in cards if card.get("horizon") == key]
        if members:
            window = str(members[0].get("horizon_window") or "").replace("-", "–")
            groups.append(f'<tr class="hz"><th colspan="8" scope="colgroup">{label} <span>{_e(window)}</span></th></tr>')
            groups.extend(_stock_rows(card, section) for card in members)
    benchmark = _e(section.get("benchmark") or "SPY")
    return (
        f'{head}<h2 id="stock-h">{number_word(len(cards)).capitalize()} {noun} to read about</h2>'
        "<p>Ranked by score within each time frame. This is a reading list, not a buy list. Open a row for the headlines "
        'and risks behind it<span class="narrow">, and for the company name and the figures that do not fit here</span>.</p></div>'
        '<table class="stocks"><thead><tr><th scope="col" class="l">Stock</th><th scope="col">Score</th>'
        f'<th scope="col">20 days<br>vs {benchmark}</th><th scope="col">63 days<br>vs {benchmark}</th>'
        '<th scope="col" class="wide">12 months to<br>a month ago</th><th scope="col" class="wide">Gap to<br>200-day avg</th>'
        '<th scope="col" class="wide">63-day<br>volatility</th><th scope="col" class="watch wide">Watch for</th></tr></thead>'
        f'<tbody>{"".join(groups)}</tbody></table></section>'
    )


def data_rows(sections: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """(label, value, is_gap) for the data notes; only recorded facts are listed."""
    rows = [("Latest price bar", format_day(sections.get("data_as_of")) or "Not recorded", False)]
    stock = sections.get("stock_section")
    if stock:
        feeds, pool = stock["feeds"], stock["pool"]
        rows.append(("Event feeds reachable", f"{feeds['total'] - feeds['failed']} of {feeds['total']}", False))
        source = _POOL_NAMES.get(str(pool["source"]), str(pool["source"]))
        rows.append(("Stock pool", f"{source}, {pool['size']} names", False))
    degraded = sections.get("data_provenance", {}).get("degraded", [])
    rows.append(("Symbols with degraded price data", str(len(degraded)) if degraded else "None", bool(degraded)))
    return rows


def render_method_notes(sections: dict[str, Any], *, published_at: str | None = None) -> str:
    """Plain notes in the open; model names and per-symbol diagnostics stay folded."""
    plain = [
        *_time_lines(sections, published_at),
        "A sector fund with less than a full year of prices is not ranked.",
        COSTS_NOTE,
        _degradation_lines(sections)[0],
    ]
    technical = [line for line in _method_lines(sections) if line != COSTS_NOTE]
    technical += _degradation_lines(sections)[1:]

    def items(lines: list[str]) -> str:
        return f'<ul class="plain">{"".join(f"<li>{_e(line)}</li>" for line in lines)}</ul>'

    return (
        f'<div id="method-quality"><h2>Method and data quality</h2>{items(plain)}'
        f"<details><summary>Technical details</summary>{items(technical)}</details>"
        f"<p>{_e(DISCLAIMER)}.</p></div>"
    )


def render_desk_sections(sections: dict[str, Any]) -> str:
    stock = sections.get("stock_section")
    return render_sector_section(sections["etf_section"]) + (render_stock_section(stock) if stock else "")


def render_research_html(report: dict[str, Any], *, published_at: str | None = None) -> str:
    sections = report["research_sections"]
    return render_desk_sections(sections) + render_method_notes(sections, published_at=published_at)
