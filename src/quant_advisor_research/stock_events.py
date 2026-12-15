"""Event and news collectors for the stock module.

Ported from PoliticalEventTrackingResearch (RSS/Atom fetch, alias matching, event typing,
dedup) and extended with per-company SEC 8-K and ticker news feeds. Every event keeps its
source link and a first-seen time; a small JSON ledger preserves first-seen across runs.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .stock_config import EDGAR_8K_URL, GOV_FEEDS, TICKER_NEWS_URL, FeedSpec, StockSpec

USER_AGENT = "QuantAdvisorResearch/1.0 (+https://github.com/QuantStrategyLab/QuantAdvisorResearch)"
MAX_XML_BYTES = 1024 * 1024
EVENT_WINDOW_DAYS = 90
LEDGER_RETENTION_DAYS = 120
EVENT_WEIGHTS = {
    "public_mention": 4,
    "policy_capital": 4,
    "procurement": 4,
    "issuer_filing": 3,
    "regulatory_action": 3,
    "company_news": 2,
    "market_reaction": 1,
}
CONFIDENCE_WEIGHTS = {"high": 3, "medium": 2, "low": 1}
# Company-level scoring accepts only named matches, as the old QAR entity gate did.
ACCEPTED_RELATIONSHIPS = frozenset({"issuer", "direct_beneficiary"})
FILING_ITEMS = {
    "1.01": ("Entry into a material agreement", "neutral"),
    "1.03": ("Bankruptcy or receivership", "bearish"),
    "2.02": ("Results of operations", "neutral"),
    "2.05": ("Exit or disposal costs", "bearish"),
    "2.06": ("Material impairments", "bearish"),
    "3.01": ("Delisting or listing-rule notice", "bearish"),
    "4.02": ("Non-reliance on prior financials", "bearish"),
    "5.02": ("Officer or director change", "neutral"),
    "7.01": ("Regulation FD disclosure", "neutral"),
    "8.01": ("Other events", "neutral"),
}
NEGATIVE_TERMS = ("avoid", "ban", "sanction", "investigation", "risk", "delay", "block", "bearish", "sell", "lawsuit")
POSITIVE_TERMS = ("partner", "award", "funding", "capital", "support", "contract", "upside", "approval", "record")


@dataclass(frozen=True)
class FeedItem:
    title: str
    link: str
    published: dt.datetime
    summary: str


@dataclass(frozen=True)
class StockEvent:
    event_id: str
    symbol: str
    event_type: str
    direction: str
    confidence: str
    title: str
    source_url: str
    source_name: str
    published_at: str
    first_seen_at: str
    relationship_type: str
    match_evidence: str
    detail: str = ""

    @property
    def accepted(self) -> bool:
        return self.relationship_type in ACCEPTED_RELATIONSHIPS and bool(self.match_evidence)


@dataclass(frozen=True)
class FeedStatus:
    feed_id: str
    ok: bool
    item_count: int
    error: str = ""


class FeedXmlError(ValueError):
    """Sanitised feed parsing failure."""


def fetch_url(url: str, *, timeout: int = 20) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, */*"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed public https feeds.
        payload = response.read(MAX_XML_BYTES + 1)
    if len(payload) > MAX_XML_BYTES:
        raise FeedXmlError("feed_xml_oversize")
    return payload


def strip_html(value: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value or "")).strip())


def parse_datetime(value: str) -> dt.datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            parsed = dt.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        except ValueError:
            return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.UTC)).astimezone(dt.UTC)


def _text(element: ET.Element, *names: str) -> str:
    for name in names:
        found = element.find(name)
        if found is not None and found.text:
            return found.text.strip()
    return ""


def _atom_link(entry: ET.Element) -> str:
    for child in entry:
        if child.tag.endswith("link") and child.attrib.get("href"):
            return child.attrib["href"]
    return _text(entry, "{http://www.w3.org/2005/Atom}id")


def parse_feed(payload: bytes, *, max_items: int = 25) -> list[FeedItem]:
    """Parse RSS or Atom without any DTD or entity support (stdlib only, size capped)."""

    head = payload[:2048].lower()
    if len(payload) > MAX_XML_BYTES or b"<!doctype" in head or b"<!entity" in payload.lower():
        raise FeedXmlError("feed_xml_rejected")
    try:
        root = ET.fromstring(payload)
    except (ET.ParseError, ValueError):
        raise FeedXmlError("feed_xml_invalid") from None
    atom = "{http://www.w3.org/2005/Atom}"
    items: list[FeedItem] = []
    for node in root.findall("./channel/item")[:max_items]:
        published = parse_datetime(_text(node, "pubDate", "{http://purl.org/dc/elements/1.1/}date"))
        items.append(
            FeedItem(_text(node, "title"), _text(node, "link") or _text(node, "guid"),
                     published or dt.datetime.now(dt.UTC), strip_html(_text(node, "description")))
        )
    for node in root.findall(f"{atom}entry")[:max_items]:
        published = parse_datetime(_text(node, f"{atom}updated", f"{atom}published"))
        items.append(
            FeedItem(_text(node, f"{atom}title"), _atom_link(node),
                     published or dt.datetime.now(dt.UTC), strip_html(_text(node, f"{atom}summary", f"{atom}content")))
        )
    return [item for item in items if item.link]


def _name_pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])")


def _ticker_pattern(ticker: str) -> re.Pattern[str]:
    escaped = re.escape(ticker)
    if len(ticker) <= 2:  # F, GE, MU, V ... only as an explicit cashtag
        return re.compile(rf"(?<![A-Za-z0-9])\${escaped}(?![A-Za-z0-9])")
    return re.compile(rf"(?<![A-Za-z0-9$])\$?{escaped}(?![A-Za-z0-9])")


def match_pool(text: str, pool: tuple[StockSpec, ...]) -> list[tuple[str, str, str]]:
    """Return (symbol, evidence, relationship) for named companies; case-sensitive proper nouns."""

    matches: list[tuple[str, str, str]] = []
    for spec in pool:
        hit = _name_pattern(spec.name).search(text) or _ticker_pattern(spec.ticker).search(text)
        if hit:
            matches.append((spec.ticker, hit.group(0), "issuer"))
            continue
        for product in spec.products:
            found = _name_pattern(product).search(text)
            if found:
                matches.append((spec.ticker, found.group(0), "direct_beneficiary"))
                break
    return matches


def infer_event_type(source_type: str, text: str) -> str:
    lowered = text.lower()
    if any(term in lowered for term in ("contract", "procurement", "award")):
        return "procurement"
    if any(term in lowered for term in ("policy", "funding", "capital", "stake")):
        return "policy_capital"
    return "regulatory_action" if source_type == "regulatory_action" else "public_mention"


def infer_direction(text: str) -> str:
    lowered = text.lower()
    if any(term in lowered for term in NEGATIVE_TERMS):
        return "bearish"
    if any(term in lowered for term in POSITIVE_TERMS):
        return "bullish"
    return "neutral"


def _event_id(feed_id: str, link: str, title: str, symbol: str) -> str:
    return f"{feed_id}-{hashlib.sha1(f'{link}|{title}'.encode()).hexdigest()[:10]}-{symbol.lower()}"


def _iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def gov_events(item: FeedItem, feed: FeedSpec, pool: tuple[StockSpec, ...], seen: str) -> list[StockEvent]:
    text = f"{item.title} {item.summary}".strip()
    events = []
    for symbol, evidence, relationship in match_pool(text, pool):
        events.append(
            StockEvent(
                _event_id(feed.feed_id, item.link, item.title, symbol), symbol,
                infer_event_type(feed.source_type, text), infer_direction(text), "high", item.title,
                item.link, feed.author, _iso(item.published), seen, relationship, evidence,
            )
        )
    return events


def filing_events(item: FeedItem, symbol: str, seen: str) -> list[StockEvent]:
    codes = re.findall(r"Item (\d\.\d{2})", item.summary)
    known = [FILING_ITEMS[code] for code in codes if code in FILING_ITEMS]
    direction = "bearish" if any(d == "bearish" for _label, d in known) else "neutral"
    detail = "; ".join(f"Item {code}: {FILING_ITEMS[code][0]}" for code in codes if code in FILING_ITEMS)
    return [
        StockEvent(
            _event_id("edgar-8k", item.link, item.title, symbol), symbol, "issuer_filing", direction, "high",
            item.title or "Form 8-K", item.link, "SEC EDGAR", _iso(item.published), seen, "issuer",
            f"per-company 8-K feed for {symbol}", detail or "Form 8-K current report",
        )
    ]


def news_events(item: FeedItem, symbol: str, seen: str) -> list[StockEvent]:
    return [
        StockEvent(
            _event_id("ticker-news", item.link, item.title, symbol), symbol, "company_news",
            infer_direction(item.title), "low", item.title, item.link, "Yahoo Finance headline feed",
            _iso(item.published), seen, "issuer", f"per-company news feed for {symbol}",
        )
    ]


class EventLedger:
    """First-seen times and recent events, persisted as JSON (kept by the Actions cache)."""

    def __init__(self, path: str | Path | None, *, now: dt.datetime) -> None:
        self.path = Path(path) if path else None
        self.now = now
        self.first_seen: dict[str, str] = {}
        self.events: dict[str, dict[str, Any]] = {}
        if self.path and self.path.exists():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                self.first_seen = dict(payload.get("first_seen", {}))
                self.events = dict(payload.get("events", {}))
            except (OSError, ValueError, AttributeError):
                self.first_seen, self.events = {}, {}

    def seen_at(self, url: str) -> str:
        return self.first_seen.setdefault(url, _iso(self.now))

    def add(self, event: StockEvent) -> None:
        self.events[event.event_id] = asdict(event)

    def recent(self, as_of: dt.date) -> list[StockEvent]:
        floor = (as_of - dt.timedelta(days=EVENT_WINDOW_DAYS)).isoformat()
        out = []
        for payload in self.events.values():
            try:
                event = StockEvent(**payload)
            except TypeError:
                continue
            if floor <= event.published_at[:10] <= as_of.isoformat():
                out.append(event)
        return sorted(out, key=lambda e: (e.published_at, e.event_id), reverse=True)

    def save(self) -> None:
        if not self.path:
            return
        cutoff = _iso(self.now - dt.timedelta(days=LEDGER_RETENTION_DAYS))
        self.events = {k: v for k, v in self.events.items() if str(v.get("published_at", "")) >= cutoff}
        self.first_seen = {k: v for k, v in self.first_seen.items() if v >= cutoff}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = {"schema_version": 1, "first_seen": self.first_seen, "events": self.events}
        self.path.write_text(json.dumps(body, sort_keys=True) + "\n", encoding="utf-8")


def _run_feed(
    feed_id: str, url: str, fetcher: Callable[[str], bytes], handle: Callable[[FeedItem], list[StockEvent]],
    ledger: EventLedger,
) -> FeedStatus:
    try:
        items = parse_feed(fetcher(url))
        count = 0
        for item in items:
            for event in handle(item):
                ledger.add(event)
                count += 1
    except Exception as exc:  # noqa: BLE001 - one feed failing must degrade, not abort.
        return FeedStatus(feed_id, False, 0, f"{type(exc).__name__}")
    return FeedStatus(feed_id, True, count)


def collect_events(
    *,
    as_of: dt.date,
    pool: tuple[StockSpec, ...],
    ledger: EventLedger,
    fetcher: Callable[[str], bytes] = fetch_url,
    pause_seconds: float = 0.15,
    budget_seconds: float = 900.0,
    clock: Callable[[], float] = time.monotonic,
) -> list[FeedStatus]:
    """Fetch government feeds plus per-company 8-K and news feeds; update the ledger."""

    started = clock()
    statuses: list[FeedStatus] = []
    jobs: list[tuple[str, str, Callable[[FeedItem], list[StockEvent]]]] = []
    for feed in GOV_FEEDS:
        jobs.append(
            (feed.feed_id, feed.url,
             lambda item, feed=feed: gov_events(item, feed, pool, ledger.seen_at(item.link)))
        )
    for spec in pool:
        jobs.append((f"8k-{spec.ticker}", EDGAR_8K_URL.format(ticker=spec.ticker),
                     lambda item, s=spec: filing_events(item, s.ticker, ledger.seen_at(item.link))))
        jobs.append((f"news-{spec.ticker}", TICKER_NEWS_URL.format(ticker=spec.ticker),
                     lambda item, s=spec: news_events(item, s.ticker, ledger.seen_at(item.link))))
    for index, (feed_id, url, handle) in enumerate(jobs):
        if clock() - started > budget_seconds:
            statuses.append(FeedStatus(feed_id, False, 0, "skipped_time_budget"))
            continue
        if index and pause_seconds > 0:
            time.sleep(pause_seconds)
        statuses.append(_run_feed(feed_id, url, fetcher, handle, ledger))
    return statuses
