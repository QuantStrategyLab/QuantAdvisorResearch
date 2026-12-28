"""The three opening sentences of a research issue: found, means, does not mean.

Fixed rules over the recorded sector and stock results. No sentence is written by hand or by
a language model, and a fact that is not recorded is left out.
"""

from __future__ import annotations

from typing import Any

from .input_status import input_gap_counts
from .research_desk import DISAGREEMENT_RANKS, is_number, number_word, ordinal_word, ranked_entries, sector_names

FUNDS = "sector funds (ETFs)"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _stock_clause(sections: dict[str, Any]) -> str:
    stock = sections.get("stock_section")
    if not stock:
        return ""
    count, size = len(stock.get("cards") or []), (stock.get("pool") or {}).get("size")
    checked = f"the {size} stocks checked" if size else "the stocks checked"
    listed = str(count) if count else "none"
    return f"; {listed} of {checked} {'is' if count == 1 else 'are'} on the reading list"


def _found(etf: dict[str, Any], compared: list[dict[str, Any]], rising: list[dict[str, Any]]) -> str:
    if not compared:
        return f"The {FUNDS} could not be compared, because none had a full year of price data"
    total, short = len(compared), len(etf["entries"]) - len(compared)
    base = f"the {total} {FUNDS} compared"
    left_out = f" ({number_word(short)} more had too little price data)" if short else ""
    if not rising:
        return f"None of {base}{left_out} gained over the past 12 months"
    leaders = [item for item in rising if item["ticker"] in etf["watchlist"]] or rising[:1]
    names = _join([sector_names(item)[0] for item in leaders])
    gained = "gained the most" if len(leaders) < len(rising) else "gained"
    only = "only " if len(leaders) == len(rising) < total else ""
    return f"Of {base}{left_out}, {only}{names} {gained} over the past 12 months"


def _means(compared: list[dict[str, Any]], rising: list[dict[str, Any]]) -> str:
    if not compared:
        return "This means the issue says nothing about which sector leads."
    if not rising:
        return "This means no sector has a rising 12-month trend, so the screen names none."
    name = sector_names(rising[0])[0]
    base = f"This means {name} has led over the past year"
    second = "a second model, which removes the effect of the wider market,"
    rank = rising[0].get("residual_momentum_rank")
    if not rank:
        return f"{base}; there is no result from the second model to compare it with."
    if rank == 1:
        return f"{base}, and {second} also ranks it first."
    ranked = sum(bool(item.get("residual_momentum_rank")) for item in compared)
    if rank - 1 >= DISAGREEMENT_RANKS:
        return f"{base}, but {second} ranks it only {ordinal_word(rank)} of {ranked}: the two models disagree."
    return f"{base}, and {second} ranks it {ordinal_word(rank)} of {ranked}."


def _does_not_mean(report: dict[str, Any], compared: list[dict[str, Any]], rising: list[dict[str, Any]]) -> str:
    sections = report["research_sections"]
    if rising:
        subject = "sectors or stocks" if (sections.get("stock_section") or {}).get("cards") else "sectors"
        claim = f"these {subject} will keep rising"
    else:
        claim = "prices will fall from here" if compared else "the sectors are weak"
    gaps, _total = input_gap_counts(report)
    data = "part of the input data is missing or out of date, " if gaps else ""
    return (
        f"It does not mean that {claim}: the screens look only at the past, {data}"
        "and nothing here is advice to buy or sell."
    )


def plain_sentences(report: dict[str, Any]) -> tuple[str, str, str]:
    sections = report["research_sections"]
    etf = sections["etf_section"]
    compared = [item for item in ranked_entries(etf) if is_number(item.get("tsmom_12m"))]
    rising = [item for item in compared if item.get("tsmom_rank")]
    return (
        f"{_found(etf, compared, rising)}{_stock_clause(sections)}.",
        _means(compared, rising),
        _does_not_mean(report, compared, rising),
    )
