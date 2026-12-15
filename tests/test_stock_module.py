from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from quant_advisor_research import stock_events as ev
from quant_advisor_research.market_confirmation import PriceBar
from quant_advisor_research.r1000_snapshot import SNAPSHOT_COLUMNS, load_snapshot
from quant_advisor_research.stock_config import STOCK_BY_TICKER, STOCK_POOL
from quant_advisor_research.stock_llm import LlmNotConfigured, LlmSettings, settings_from_env, summarise_cards, validate_summary
from quant_advisor_research.stock_scoring import breadth_defense, compute_features, horizon_action, horizon_scores, quant_scores
from quant_advisor_research.stock_section import build_stock_section, choose_pool

AS_OF = dt.date(2026, 12, 12)
NOW = dt.datetime(2026, 12, 13, 12, 0, tzinfo=dt.UTC)


def _bars(count: int, daily: float, *, wobble: float = 0.0, end: dt.date = AS_OF) -> list[PriceBar]:
    dates, current = [], end
    while len(dates) < count:
        if current.weekday() < 5:
            dates.append(current)
        current -= dt.timedelta(days=1)
    dates.reverse()
    price, out = 100.0, []
    for index, day in enumerate(dates):
        out.append(PriceBar(date=day, close=price, volume=2_000_000.0))
        price *= 1.0 + daily + (wobble if index % 2 else -wobble)
    return out


RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>NIST awards contract to NVIDIA for AI standards</title><link>https://www.nist.gov/news/a1</link>
<pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate><description>Funding for Blackwell research.</description></item>
<item><title>Visa requirements change</title><link>https://www.nist.gov/news/a2</link>
<pubDate>Fri, 11 Dec 2026 11:00:00 GMT</pubDate><description>Nothing about companies.</description></item>
</channel></rss>"""
ATOM_8K = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title>8-K - Current report</title><link href="https://www.sec.gov/Archives/edgar/data/1/0001-26-000001-index.htm"/>
<updated>2026-12-10T21:00:00-05:00</updated>
<summary type="html">&lt;b&gt;Filed:&lt;/b&gt; 2026-12-10 Item 2.02: Results of Operations Item 4.02: Non-Reliance</summary>
</entry></feed>"""


def test_parse_feed_handles_rss_and_atom_and_rejects_entities() -> None:
    assert [i.link for i in ev.parse_feed(RSS)] == ["https://www.nist.gov/news/a1", "https://www.nist.gov/news/a2"]
    assert ev.parse_feed(ATOM_8K)[0].published.year == 2026
    with pytest.raises(ev.FeedXmlError):
        ev.parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss><channel/></rss>')


def test_alias_matching_is_named_and_case_sensitive() -> None:
    pool = STOCK_POOL
    hits = {s: (e, r) for s, e, r in ev.match_pool("NIST awards contract to NVIDIA; Blackwell; Visa requirements", pool)}
    assert hits["NVDA"][1] == "issuer"
    assert "V" not in hits and "MU" not in hits and "F" not in hits  # common words and short tickers never match
    assert dict((s, r) for s, _e, r in ev.match_pool("The Blackwell platform", pool))["NVDA"] == "direct_beneficiary"
    assert any(s == "F" for s, _e, _r in ev.match_pool("shares of $F rose", pool))


def test_collect_events_keeps_source_first_seen_and_dedupes(tmp_path: Path) -> None:
    pool = (STOCK_BY_TICKER["NVDA"], STOCK_BY_TICKER["AAPL"])

    def fetcher(url: str) -> bytes:
        if "browse-edgar" in url and "NVDA" in url:
            return ATOM_8K
        if "nist-news" in url or url.endswith("/news/rss.xml"):
            return RSS
        raise OSError("down")

    ledger = ev.EventLedger(tmp_path / "ledger.json", now=NOW)
    statuses = ev.collect_events(as_of=AS_OF, pool=pool, ledger=ledger, fetcher=fetcher, pause_seconds=0)
    ledger.save()
    assert any(not s.ok for s in statuses) and any(s.ok for s in statuses)
    events = ledger.recent(AS_OF)
    kinds = {(e.symbol, e.event_type) for e in events}
    assert ("NVDA", "procurement") in kinds and ("NVDA", "issuer_filing") in kinds
    filing = next(e for e in events if e.event_type == "issuer_filing")
    assert filing.direction == "bearish" and "Item 4.02" in filing.detail
    assert filing.source_url.startswith("https://www.sec.gov/") and filing.first_seen_at == "2026-12-13T12:00:00Z"
    later = ev.EventLedger(tmp_path / "ledger.json", now=NOW + dt.timedelta(days=7))
    assert later.seen_at(filing.source_url) == "2026-12-13T12:00:00Z"  # first-seen survives a later run
    assert json.loads((tmp_path / "ledger.json").read_text())["events"]


def test_collect_events_respects_time_budget() -> None:
    ticks = iter(range(0, 10_000, 100))
    statuses = ev.collect_events(
        as_of=AS_OF, pool=(STOCK_BY_TICKER["AAPL"],), ledger=ev.EventLedger(None, now=NOW),
        fetcher=lambda url: RSS, pause_seconds=0, budget_seconds=150, clock=lambda: next(ticks),
    )
    assert any(s.error == "skipped_time_budget" for s in statuses)


def test_features_follow_snapshot_definitions_and_gate_on_history() -> None:
    full = compute_features(_bars(300, 0.001))
    assert full["eligible"] and full["mom_12_1"] > 0 and full["sma200_gap"] > 0 and full["maxdd_126"] <= 0
    short = compute_features(_bars(130, 0.001))
    assert short["eligible"] is False and short["mom_12_1"] is None


def test_quant_scores_are_sector_normalised_and_breadth_defense_thresholds() -> None:
    feats, sectors = {}, {}
    for index in range(10):
        sym = f"S{index}"
        feats[sym] = compute_features(_bars(300, 0.0004 + index * 0.0002, wobble=0.004))
        sectors[sym] = "A" if index < 5 else "B"
    scores = quant_scores(feats, sectors)
    assert scores["S4"]["sector_normalised"] is True
    assert scores["S4"]["score"] > scores["S0"]["score"]
    assert breadth_defense(feats)["state"] == "normal"
    falling = {s: compute_features(_bars(300, -0.001)) for s in ("X1", "X2", "X3")}
    assert breadth_defense(falling)["state"] == "hard_defense"


def test_horizon_blend_and_gates_match_the_original_rules() -> None:
    comps = {"source": 0.6, "theme": 0.8, "quant": 0.7, "market": 0.7, "ai": None}
    scores = horizon_scores(comps)
    assert scores["short"] == pytest.approx(0.6 * 0.25 + 0.8 * 0.30 + 0.7 * 0.45, abs=1e-3)
    assert horizon_action("short", scores["short"], comps) == "leader"
    assert horizon_action("short", scores["short"], {**comps, "market": None}) == "skip"
    assert horizon_action("medium", 0.2, comps) == "skip"


def _stock_section(events: list, pool=STOCK_POOL[:8], daily=0.001):
    spy = _bars(300, 0.0004)
    bars = {s.ticker: _bars(300, daily + i * 0.0001, wobble=0.003) for i, s in enumerate(pool)}
    return build_stock_section(
        as_of=AS_OF, generated_at="2026-12-13T12:00:00Z", pool=pool, pool_source="curated_fallback", bars=bars,
        spy_bars=spy, events=events, feed_statuses=[ev.FeedStatus("nist-news", True, 2)],
    )


def test_cards_cite_sources_with_first_seen_risks_horizon_and_as_of() -> None:
    event = ev.StockEvent(
        "e1", "NVDA", "procurement", "bullish", "high", "NIST awards contract to NVIDIA", "https://www.nist.gov/news/a1",
        "NIST", "2026-12-11T10:00:00Z", "2026-12-13T12:00:00Z", "issuer", "NVIDIA",
    )
    pool = (STOCK_BY_TICKER["NVDA"], STOCK_BY_TICKER["AMD"], STOCK_BY_TICKER["MU"], STOCK_BY_TICKER["INTC"])
    section = _stock_section([event], pool=pool)
    assert section["execution_allowed"] is False and section["model"] == "multi_indicator_v1"
    assert section["cards"], "rising names with theme, quant and price support should produce observations"
    for card in section["cards"]:
        assert card["horizon"] in {"short", "medium", "long"} and card["as_of"] == "2026-12-12"
        assert card["action_label"] in {"Screen leader", "Watchlist"}
        assert card["risks"], "every card lists risks"
        for reason in card["reasons"]:
            assert reason["source_name"] and reason["first_seen_at"] and reason["source_url"].startswith("https://")
    nvda = [c for c in section["cards"] if c["ticker"] == "NVDA"]
    if nvda:
        event_reason = next(r for r in nvda[0]["reasons"] if r["factor"] == "events")
        assert event_reason["source_url"] == "https://www.nist.gov/news/a1"
        assert event_reason["first_seen_at"] == "2026-12-13T12:00:00Z"


def test_unaccepted_context_events_do_not_score() -> None:
    weak = ev.StockEvent("e2", "AMD", "public_mention", "neutral", "high", "x", "https://a.gov/x", "A",
                         "2026-12-11T00:00:00Z", "2026-12-13T00:00:00Z", "industry_context", "")
    from quant_advisor_research.stock_scoring import source_component
    assert source_component([weak], AS_OF)[0] == 0.0


def test_snapshot_reader_validates_and_documents_the_access_gap(tmp_path: Path) -> None:
    rows = ["as_of,symbol,sector,close,volume,adv20_usd,history_days,mom_6_1,mom_12_1,sma200_gap,vol_63,maxdd_126,eligible"]
    for i in range(12):
        rows.append(f"2026-12-01,S{i},Tech,100,1000000,50000000,300,0.{i},0.{i},0.0{i},0.3,-0.1,True")
    path = tmp_path / "snap.csv"
    path.write_text("\n".join(rows) + "\n")
    loaded, reason = load_snapshot(str(path), as_of=AS_OF)
    assert len(loaded) == 12 and reason == "snapshot_as_of_2026-12-01"
    pool, source = choose_pool(loaded)
    assert source == "r1000_snapshot" and len(pool) == 12
    assert load_snapshot(str(path), as_of=dt.date(2027, 3, 1))[1] == "snapshot_stale_or_future"
    assert load_snapshot(None, as_of=AS_OF) == ({}, "not_configured")
    assert load_snapshot(str(tmp_path / "missing.csv"), as_of=AS_OF)[0] == {}
    assert choose_pool({})[1] == "curated_fallback"
    assert set(SNAPSHOT_COLUMNS) >= {"mom_6_1", "mom_12_1", "sma200_gap", "vol_63", "maxdd_126", "adv20_usd"}


def test_llm_hook_is_off_by_default_and_fails_closed() -> None:
    assert settings_from_env({}).enabled is False
    cards = [{"ticker": "NVDA", "reasons": [{"source_url": "https://a.gov/x"}], "risks": []}]
    assert summarise_cards(cards, LlmSettings()) == cards and "summary" not in cards[0]
    with pytest.raises(LlmNotConfigured):
        summarise_cards(cards, LlmSettings(enabled=True))
    allowed = {"https://a.gov/x"}
    assert validate_summary({"sentences": [{"text": "ok", "cites": ["https://a.gov/x"]}]}, allowed)
    assert not validate_summary({"sentences": [{"text": "uncited", "cites": []}]}, allowed)
    assert not validate_summary({"sentences": [{"text": "bad", "cites": ["https://evil.example/x"]}]}, allowed)
    ok = summarise_cards(cards, LlmSettings(enabled=True), client=lambda payload: {"sentences": [{"text": "t", "cites": ["https://a.gov/x"]}]})
    assert "summary" in ok[0]
    bad = [{"ticker": "X", "reasons": [{"source_url": "https://a.gov/x"}], "risks": []}]
    assert "summary" not in summarise_cards(bad, LlmSettings(enabled=True), client=lambda p: {"sentences": [{"text": "t", "cites": []}]})[0]
