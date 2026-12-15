from __future__ import annotations

import datetime as dt
import html
import json
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote

from .advisory_report import display_number, display_percent, sector_label, theme_label
from .recommendation_reason import (
    all_scores_below_threshold,
    final_decisions_recorded,
    format_empty_recommendation_line,
    has_final_recommendations,
    inputs_verified,
    ranking_evidence_complete,
    threshold_unmet,
)
from .research_render import has_research_sections, render_research_html
from .research_sections import DISCLAIMER
from .time_contract import is_report_expired

CADENCE_LABELS_ZH = {
    "daily": "日度",
    "weekly": "周度",
    "monthly": "月度",
}

HORIZON_COLUMNS = (
    ("long", "长线", "1-3年"),
    ("medium", "中线", "2-12周"),
    ("short", "短线", "1-10个交易日"),
)
INDEX_HISTORY_LIMIT = 5
RSS_ITEM_LIMIT = 20
TREND_WINDOW = 12
TREND_MIN_POINTS = 3
SPARKLINE_WIDTH = 120.0
SPARKLINE_HEIGHT = 40.0

SITE_ICON_FILENAME = "favicon.svg"
SITE_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="4" y="4" width="56" height="56" rx="12" fill="#172033"/>
  <rect x="15" y="17" width="34" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="29" width="24" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="41" width="14" height="7" rx="1.5" fill="#4fb3a7"/>
</svg>
"""


def slug(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return text or "report"


def format_datetime(value: str) -> str:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = dt.datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.astimezone(dt.UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")


def report_filename(report: dict[str, Any]) -> str:
    return f"{report['as_of']}-{slug(report['cadence'])}-model-recommendations.html"


def cadence_label(report: dict[str, Any]) -> str:
    cadence = str(report.get("cadence", ""))
    return CADENCE_LABELS_ZH.get(cadence, cadence.title())


def format_theme_ids(theme_ids: Any) -> str:
    if isinstance(theme_ids, str):
        theme_ids = [theme_ids]
    if not isinstance(theme_ids, list):
        theme_ids = []
    return ", ".join(theme_label(theme_id) for theme_id in theme_ids) or "无"


def format_candidate_theme_ids(candidate: dict[str, Any]) -> str:
    theme_name_by_id = {
        str(theme.get("theme_id", "")): str(theme.get("theme_name", ""))
        for theme in candidate.get("themes", [])
        if isinstance(theme, dict)
    }
    labels = [
        theme_label(theme_id, theme_name_by_id.get(str(theme_id), ""))
        for theme_id in candidate.get("theme_ids", [])
    ]
    return ", ".join(labels) or "无"


SITE_BASE_CSS = """
    :root {
      color-scheme: light;
      --canvas: #f4f5f8;
      --surface: #ffffff;
      --surface-2: #f0f2f6;
      --ink: #111318;
      --ink-2: #444c5c;
      --ink-3: #5d6678;
      --rule: #e4e7ee;
      --rule-strong: #cdd2dd;
      --accent: #0058cc;
      --accent-ink: #ffffff;
      --accent-soft: #edf4ff;
      --focus: #0066e6;
      --ok: #0c6e46;       --ok-bg: #e9f7f0;
      --warn: #8f5100;     --warn-bg: #fef5e6;
      --bad: #b02238;      --bad-bg: #fdecef;
      --unk: #5c6578;      --unk-bg: #eef0f4;
      --info: #0058cc;     --info-bg: #edf4ff;
      --shadow-card: 0 1px 2px rgba(17, 19, 24, 0.04), 0 10px 28px -14px rgba(17, 19, 24, 0.09);
      --serif: "Source Serif 4", "Source Serif Pro", "IBM Plex Serif", Georgia, "Noto Serif SC", "Songti SC", serif;
      --sans: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", system-ui, sans-serif;
      --mono: ui-monospace, "SF Mono", "SFMono-Regular", "IBM Plex Mono", Menlo, Consolas, "Noto Sans Mono CJK SC", monospace;
      --measure: 72ch;
      /* Night masthead/footer and calm card surfaces. */
      --night: #101820;
      --night-2: #17222c;
      --night-ink: #f5f2ea;
      --night-muted: #b9c0c8;
      --night-line: #2a3540;
      --night-accent: #c9a86a;
      --tint: #eef1f5;
      --tint-2: #e6ebf2;
      --meter-track: #d5dbe5;
      --meter-fill: #2f6f5e;
      --meter-threshold: #8a5a20;
      --fw-heading: 400;
      --fw-label: 500;
    }
    html[data-theme="dark"] {
      color-scheme: dark;
      --canvas: #0a0c11;
      --surface: #121620;
      --surface-2: #191f2c;
      --ink: #f3f5f9;
      --ink-2: #a8b1c2;
      --ink-3: #8c96a8;
      --rule: #212736;
      --rule-strong: #323b4f;
      --accent: #6bb0ff;
      --accent-ink: #0a0c11;
      --accent-soft: #172235;
      --focus: #6bb0ff;
      --ok: #34d399;       --ok-bg: #112b22;
      --warn: #fbbf24;     --warn-bg: #2b2110;
      --bad: #fb7185;      --bad-bg: #2f141c;
      --unk: #97a1b4;      --unk-bg: #1c2230;
      --info: #6bb0ff;     --info-bg: #172235;
      --shadow-card: 0 1px 0 rgba(255, 255, 255, 0.04) inset, 0 12px 30px -16px rgba(0, 0, 0, 0.6);
      --night: #070b0f;
      --night-2: #0d141a;
      --night-ink: #f3f1e9;
      --night-muted: #a9b2bc;
      --night-line: #22303a;
      --night-accent: #d8bd86;
      --tint: #161d28;
      --tint-2: #1b2431;
      --meter-track: #2c3746;
      --meter-fill: #6fbfa9;
      --meter-threshold: #e0b26a;
    }
    @media (prefers-color-scheme: dark) {
      html[data-theme="auto"] {
        color-scheme: dark;
        --canvas: #0a0c11; --surface: #121620; --surface-2: #191f2c;
        --ink: #f3f5f9; --ink-2: #a8b1c2; --ink-3: #8c96a8;
        --rule: #212736; --rule-strong: #323b4f;
        --accent: #6bb0ff; --accent-ink: #0a0c11; --accent-soft: #172235; --focus: #6bb0ff;
        --ok: #34d399; --ok-bg: #112b22; --warn: #fbbf24; --warn-bg: #2b2110;
        --bad: #fb7185; --bad-bg: #2f141c; --unk: #97a1b4; --unk-bg: #1c2230;
        --info: #6bb0ff; --info-bg: #172235;
        --shadow-card: 0 1px 0 rgba(255, 255, 255, 0.04) inset, 0 12px 30px -16px rgba(0, 0, 0, 0.6);
        --night: #070b0f; --night-2: #0d141a; --night-ink: #f3f1e9;
        --night-muted: #a9b2bc; --night-line: #22303a; --night-accent: #d8bd86;
        --tint: #161d28; --tint-2: #1b2431;
        --meter-track: #2c3746; --meter-fill: #6fbfa9; --meter-threshold: #e0b26a;
      }
    }

    /* Locale switching: both strings are emitted; the inactive locale is hidden. */
    html[data-locale="zh-CN"] [data-l="en"],
    html[data-locale="en"] [data-l="zh"] { display: none !important; }

    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    html { -webkit-text-size-adjust: 100%; }
    body {
      margin: 0; background: var(--canvas); color: var(--ink);
      font: 15px/1.6 var(--sans); font-feature-settings: "tnum" 1;
    }
    a { color: var(--accent); text-underline-offset: 2px; }
    a:hover { text-decoration-thickness: 2px; }
    :focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; border-radius: 2px; }
    .skip-link { position: absolute; left: 12px; top: -48px; background: var(--accent); color: var(--accent-ink);
      padding: 8px 12px; z-index: 10; text-decoration: none; font-weight: 500; }
    .skip-link:focus { top: 8px; }
    .num, time, .mono { font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: .93em; }
    .wrap { max-width: 1200px; margin: 0 auto; padding: 0 32px; }

    /* Night masthead */
    header.masthead, header { background: var(--night); color: var(--night-ink); }
    .utility { background: var(--night); border-bottom: 1px solid var(--night-line); color: var(--night-ink); }
    .utility .wrap { display: flex; align-items: center; justify-content: space-between; gap: 16px; min-height: 56px; }
    .brand { display: flex; align-items: center; gap: 10px; color: var(--night-ink); text-decoration: none; }
    .brand svg { width: 26px; height: 26px; display: block; }
    .mark-plate { fill: var(--night-accent); } .mark-bar { fill: var(--night); } .mark-bar-accent { fill: var(--night-ink); }
    .brand-name { font-weight: 500; letter-spacing: .01em; }
    .brand-sep { width: 1px; height: 18px; background: var(--night-line); }
    .brand-unit { color: var(--night-muted); font-size: 14px; }
    .controls { display: flex; gap: 10px; align-items: center; }
    .seg { display: inline-flex; border: 1px solid var(--night-line); border-radius: 999px; overflow: hidden; background: rgba(255, 255, 255, .05); padding: 2px; gap: 2px; }
    .seg button { font: 500 13px/1 var(--sans); color: var(--night-muted); background: transparent; border: 0; border-radius: 999px;
      padding: 6px 11px; cursor: pointer; min-height: 28px; transition: background 150ms ease, color 150ms ease; }
    .seg button[aria-pressed="true"] { background: rgba(255, 255, 255, .14); color: var(--night-ink); box-shadow: 0 1px 2px rgba(0, 0, 0, 0.18); }
    .seg-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
    .primary-nav { background: var(--night-2); border-bottom: 1px solid var(--night-line); }
    .primary-nav ul { list-style: none; display: flex; gap: 4px; margin: 0; padding: 0; }
    .primary-nav a { display: inline-block; padding: 11px 12px; color: var(--night-muted); text-decoration: none; font-size: 14px;
      border-bottom: 2px solid transparent; }
    .primary-nav a[aria-current="page"] { color: var(--night-ink); border-bottom-color: var(--night-accent); font-weight: 500; }
    .primary-nav a:hover { color: var(--night-ink); }
    .ext { font-size: 11px; color: var(--night-muted); margin-left: 2px; }
    .research-strip { background: var(--night); border-bottom: 1px solid var(--night-line); color: var(--night-muted); font-size: 12.5px; }
    .research-strip .wrap { padding-top: 7px; padding-bottom: 7px; display: flex; gap: 14px; flex-wrap: wrap; }
    .research-strip b { color: var(--night-accent); font-weight: var(--fw-label); letter-spacing: .04em; }

    /* Provenance strip: one quiet dot per source, colour only for stale/failed. */
    .provenance { background: var(--surface); border-bottom: 1px solid var(--rule); }
    .provenance .wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; padding-top: 8px; padding-bottom: 8px;
      color: var(--ink-3); font-size: 12.5px; }
    .prov-window { color: var(--ink-2); font-weight: var(--fw-label); letter-spacing: .04em; }
    .prov-list { list-style: none; display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 0; padding: 0; }
    .prov-item { display: inline-flex; align-items: center; gap: 6px; color: var(--ink-2); min-width: 0; }
    .prov-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink-3); opacity: .55; flex: none; }
    .prov-item[data-state="stale"] { color: var(--warn); }
    .prov-item[data-state="stale"] .prov-dot { background: var(--warn); opacity: 1; }
    .prov-item[data-state="failed"] { color: var(--bad); }
    .prov-item[data-state="failed"] .prov-dot { background: var(--bad); opacity: 1; }
    .prov-item[data-state="unknown"] .prov-dot { background: transparent; border: 1px solid var(--ink-3); opacity: 1; }

    /* Page sections */
    main { padding: 28px 0 48px; }
    .overline { font: 500 12px/1.4 var(--sans); letter-spacing: .1em; text-transform: uppercase; color: var(--ink-3); margin: 0 0 6px; }
    h1 { font: var(--fw-heading) 30px/1.25 var(--serif); margin: 0 0 10px; letter-spacing: -.005em; }
    h2 { font: var(--fw-heading) 19px/1.35 var(--serif); margin: 0; }
    h3 { font: var(--fw-heading) 15px/1.4 var(--sans); margin: 0; }
    strong, b { font-weight: var(--fw-label); }
    .panel { background: var(--surface); border: 1px solid var(--rule); border-radius: 16px; box-shadow: var(--shadow-card); }
    .panel-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 16px 20px;
      border-bottom: 1px solid var(--rule); border-radius: 16px 16px 0 0; }
    .panel-head .aside { color: var(--ink-3); font-size: 13px; }
    .panel-body { padding: 18px 20px; }
    .section { margin-top: 22px; }
    .muted { color: var(--ink-2); }
    .small { font-size: 13px; }
    .lead { font-size: 16px; line-height: 1.7; color: var(--ink); max-width: var(--measure); margin: 0; }

    /* Periodical issue line: cadence and report date, plus the issue number when known. */
    .issue-line { font: 500 12px/1.5 var(--sans); letter-spacing: .06em; color: var(--ink-3);
      margin: 0 0 8px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }

    /* Key facts grid */
    .facts { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); margin: 0; border-top: 1px solid var(--rule); }
    .facts div { padding: 12px 20px; border-right: 1px solid var(--rule); }
    .facts div:last-child { border-right: 0; }
    .facts dt { font-size: 12px; color: var(--ink-3); letter-spacing: .02em; }
    .facts dd { margin: 3px 0 0; font-size: 14px; color: var(--ink); }

    /* Status badges: always text + glyph, never colour alone */
    .badge { display: inline-flex; align-items: center; gap: 6px; font: 500 12px/1 var(--sans); letter-spacing: .01em;
      padding: 5px 10px; border-radius: 999px; border: 1px solid currentColor; white-space: nowrap; }
    .facts .badge { white-space: normal; line-height: 1.3; padding-block: 3.2px; min-height: 24px; }
    .badge::before { content: ""; width: 7px; height: 7px; display: inline-block; flex: none; }
    .b-ok { color: var(--ok); background: var(--ok-bg); } .b-ok::before { background: currentColor; border-radius: 50%; }
    .b-warn { color: var(--warn); background: var(--warn-bg); } .b-warn::before { border: 1.5px solid currentColor; transform: rotate(45deg); width: 6px; height: 6px; }
    .b-bad { color: var(--bad); background: var(--bad-bg); } .b-bad::before { background: currentColor; width: 8px; height: 2px; }
    .b-unk { color: var(--unk); background: var(--unk-bg); } .b-unk::before { border: 1.5px dashed currentColor; border-radius: 50%; }
    .b-info { color: var(--info); background: var(--info-bg); } .b-info::before { border: 1.5px solid currentColor; border-radius: 50%; }

    /* Notices */
    .notice { border: 1px solid var(--rule); border-left: 4px solid var(--unk); background: var(--surface); padding: 12px 16px;
      border-radius: 2px; margin: 0 0 18px; }
    .notice p { margin: 0; } .notice p + p { margin-top: 4px; }
    .notice strong { font-weight: 500; }
    .n-warn { border-left-color: var(--warn); background: var(--warn-bg); }
    .n-bad { border-left-color: var(--bad); background: var(--bad-bg); }
    .n-info { border-left-color: var(--info); background: var(--info-bg); }
    .n-ok { border-left-color: var(--ok); background: var(--ok-bg); }

    /* Tables */
    table { width: 100%; border-collapse: collapse; }
    th, td { text-align: left; vertical-align: top; padding: 11px 14px; border-bottom: 1px solid var(--rule); }
    thead th { font: 500 12px/1.3 var(--sans); color: var(--ink-3); letter-spacing: .04em; background: var(--surface-2); }
    tbody tr:last-child td, tbody tr:last-child th { border-bottom: 0; }
    td.num, th.num { text-align: right; white-space: nowrap; }
    .hz-name { font-weight: 500; }
    .hz-window { color: var(--ink-3); font-size: 13px; display: block; }
    .sym { font: 500 13.5px/1 var(--mono); padding: 4px 7px; border: 1px solid var(--rule-strong); border-radius: 3px;
      display: inline-block; margin: 0 6px 6px 0; color: var(--ink); background: var(--surface-2); }
    .none { color: var(--ink-2); }
    .reason { display: block; color: var(--ink-3); font-size: 13px; margin-top: 2px; }
    .gate { color: var(--ink-3); }
    .footnote { color: var(--ink-3); font-size: 12.5px; padding: 10px 20px 14px; margin: 0; border-top: 1px solid var(--rule); }

    /* Footer: night band matching the masthead. */
    footer { border-top: 1px solid var(--night-line); background: var(--night); color: var(--night-muted); font-size: 13px; }
    footer .wrap { padding-top: 22px; padding-bottom: 28px; display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 24px; }
    footer p { margin: 0 0 6px; }
    footer a { color: var(--night-ink); }
    footer ul { list-style: none; margin: 0; padding: 0; }
    footer li { margin-bottom: 4px; }
    .disclaimer { font-size: 13.5px; color: var(--night-muted); max-width: var(--measure); }
    .disclaimer p { margin: 0 0 8px; }
    .disclaimer strong { color: var(--night-ink); }

    /* Hover/focus/tap tips replace visible method and threshold paragraphs. */
    .tip { position: relative; display: inline-flex; align-items: center; gap: 4px; cursor: help; color: var(--ink-2);
      text-decoration: underline dotted; text-underline-offset: 3px; }
    .tip-body { display: none; position: absolute; z-index: 30; left: 0; top: calc(100% + 6px); width: max-content;
      max-width: min(320px, calc(100vw - 32px)); padding: 8px 10px; background: var(--surface); color: var(--ink);
      border: 1px solid var(--rule-strong); border-radius: 8px; box-shadow: var(--shadow-card);
      font: 400 12.5px/1.55 var(--sans); text-align: left; white-space: normal; }
    .tip:hover .tip-body, .tip:focus .tip-body, .tip:focus-within .tip-body, .tip[data-open] .tip-body { display: block; }
    .tip-body a { color: var(--accent); }
    .tips { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: center; }
    .tips .tip { font-size: 13px; }
    .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }

    /* Collapsible evidence table inside a surface card. */
    details.evidence { margin-top: 22px; }
    details.evidence > summary { list-style: none; cursor: pointer; display: flex; align-items: baseline; justify-content: space-between;
      gap: 12px; padding: 15px 20px; border-bottom: 1px solid var(--rule); border-radius: 16px 16px 0 0; }
    details.evidence > summary::-webkit-details-marker { display: none; }
    details.evidence > summary::after { content: "+"; margin-left: auto; color: var(--ink-3); font: 400 18px/1 var(--sans); }
    details.evidence[open] > summary::after { content: "−"; }
    details.evidence > summary .panel-title { font: var(--fw-heading) 19px/1.35 var(--serif); color: var(--ink); }
    details.evidence > summary .aside { color: var(--ink-3); font-size: 12.5px; }
    details.evidence table { background: var(--surface); }
    details.evidence tr.row-stale td, details.evidence tr.row-stale th,
    details.evidence tr.is-stale td, details.evidence tr.is-stale th { color: var(--ink-3); background: var(--surface-2); }
    details.evidence tr.row-excluded td, details.evidence tr.row-excluded th,
    details.evidence tr.is-excluded td, details.evidence tr.is-excluded th { color: var(--ink-3); background: var(--surface-2); }
    details.evidence tr.row-unknown td, details.evidence tr.row-unknown th { color: var(--ink-3); background: var(--surface-2); }
    details.evidence tr.row-stale .badge, details.evidence tr.row-excluded .badge,
    details.evidence tr.row-unknown .badge { opacity: 1; }

    /* Archive sidebar. */
    .side { display: grid; gap: 16px; }
    .archive-sidebar { padding: 16px 18px; }
    .archive-sidebar h2 { font-size: 15px; margin-bottom: 8px; }
    .archive-sidebar ul { list-style: none; margin: 0; padding: 0; }
    .archive-sidebar li { margin: 6px 0; }
    .archive-layout { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 22px; align-items: start; }
"""

REPORT_PAGE_CSS = """
    .crumbs { font-size: 13px; color: var(--ink-3); margin: 0 0 14px; }
    .crumbs a { color: var(--ink-2); }
    .toc { position: sticky; top: 16px; font-size: 13.5px; }
    .toc ol { margin: 0; padding: 14px 20px 14px 36px; }
    .toc li { margin: 4px 0; }
    .report-grid { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 22px; align-items: start; }
    /* Horizon cards are separated by fill, never borders. */
    .cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; padding: 16px 20px 18px; }
    .col, .hz-card { border: 0; background: var(--tint); border-radius: 14px; min-width: 0; overflow: visible; }
    .col:nth-child(2) { background: var(--tint-2); }
    .col:last-child { border: 0; }
    .col-head { padding: 16px 16px 8px; border: 0; background: transparent; }
    .col-head .scoreline { margin-top: 6px; font-size: 12.5px; color: var(--ink-3); }
    .col-body { padding: 0 16px 14px; }
    .hz-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
    .hz-conclusion { margin: 8px 0 0; color: var(--ink-2); font-size: 13.5px; }
    .hz-themes { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
    .theme-tag { display: inline-block; padding: 3px 8px; border-radius: 999px; background: var(--surface);
      color: var(--ink-2); font-size: 11.5px; line-height: 1.4; }
    /* Confidence meter: the track uses its own token so it stays visible on tinted cards. */
    .meter { margin-top: 12px; }
    .meter-head { display: flex; justify-content: space-between; gap: 8px; font: 500 11.5px/1.4 var(--sans);
      letter-spacing: .02em; color: var(--ink-3); }
    .meter-track { position: relative; display: block; height: 6px; margin-top: 5px; border-radius: 999px;
      background: var(--meter-track); box-shadow: inset 0 0 0 1px var(--rule-strong); }
    .meter-fill { display: block; height: 100%; width: var(--meter-value, 0%); border-radius: 999px; background: var(--meter-fill); }
    .meter-threshold { position: absolute; left: var(--meter-threshold, 100%); top: -3px; bottom: -3px; width: 2px;
      background: var(--meter-threshold); border-radius: 1px; }
    .meter-threshold::after { content: ""; position: absolute; left: -2px; top: -2px; width: 6px; height: 6px;
      border-radius: 50%; background: var(--meter-threshold); }
    /* 12-issue confidence sparkline: plain 2 px strokes, CSS tokens, no animation. */
    .sparkline { margin: 10px 0 0; min-width: 0; }
    .sparkline-svg { display: block; width: 100%; max-width: 100%; height: 40px; overflow: visible; }
    .sparkline-line { fill: none; stroke: var(--meter-fill); stroke-width: 2; }
    .sparkline-threshold { stroke: var(--meter-threshold); stroke-width: 2; stroke-dasharray: 3 3; }
    .sparkline-ends { display: flex; justify-content: space-between; gap: 8px; margin-top: 4px;
      font: 500 11px/1.4 var(--sans); color: var(--ink-3); }
    .hz-empty { margin-top: 10px; padding: 12px; border-radius: 10px; background: var(--surface); }
    .hz-empty strong { display: block; font-weight: var(--fw-label); color: var(--ink); }
    .hz-empty .hz-empty-note { display: block; margin-top: 3px; color: var(--ink-3); font-size: 12px; }
    .pick { padding: 12px 0; border: 0; box-shadow: inset 0 1px 0 var(--rule); }
    .pick:first-child { box-shadow: none; }
    .pick:last-child { border: 0; }
    .pick-head { display: flex; align-items: baseline; gap: 10px; }
    .rank { font: 500 12px/1 var(--mono); color: var(--ink-3); }
    .pick-sym { font: var(--fw-label) 16px/1.2 var(--mono); }
    .pick-name { color: var(--ink-2); font-size: 13.5px; margin: 2px 0 8px; }
    .pick dl { margin: 0; }
    .pick dt { font-size: 12px; color: var(--ink-3); margin-top: 8px; }
    .pick dd { margin: 2px 0 0; font-size: 14px; }
    .srclang { display: inline-block; font-size: 11.5px; color: var(--ink-3); border: 1px solid var(--rule); border-radius: 2px;
      padding: 1px 5px; margin-bottom: 4px; }
    .empty-col { color: var(--ink-2); padding: 16px 0; margin: 0; }
    .status-cell { white-space: nowrap; }
    code, .code { font-family: var(--mono); font-size: 12.5px; color: var(--ink-2); word-break: break-word; }
    .src-url { font-family: var(--mono); font-size: 13px; word-break: break-all; }
    .legend { display: flex; gap: 8px; flex-wrap: wrap; padding: 12px 20px; border-top: 1px solid var(--rule); align-items: center; }
    .theme-candidates, .theme-momentum, .recommendation-section, .recommendation, .monitor-note, .horizon-note { display: none; }
"""

INDEX_PAGE_CSS = """
    .home-grid { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 22px; align-items: start; }
    .actions { display: flex; gap: 12px; align-items: center; padding: 14px 20px; border-top: 1px solid var(--rule); flex-wrap: wrap; }
    .btn { display: inline-flex; align-items: center; gap: 8px; background: var(--accent); color: var(--accent-ink);
      text-decoration: none; padding: 9px 14px; border-radius: 3px; font-weight: 500; font-size: 14px; min-height: 40px; }
    .btn-ghost { background: transparent; color: var(--accent); border: 1px solid var(--rule-strong); }
    .recent table td { padding: 10px 16px; }
    .recent a.rowlink { text-decoration: none; color: var(--ink); font-family: var(--mono); }
    .recent a.rowlink:hover { text-decoration: underline; }
    .check-summary { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
"""

ARCHIVE_PAGE_CSS = """
    .month { margin-top: 22px; }
    .month h2 { display: flex; align-items: baseline; gap: 10px; }
    .month h2 .count { font: 500 13px/1 var(--sans); color: var(--ink-3); }
    .arch td { font-size: 14px; }
    .hz-mini { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; font-size: 13px; }
    .hz-mini > span:nth-child(odd) { color: var(--ink-3); }
"""

# Emitted after the page CSS: at equal specificity these overrides would otherwise lose.
SITE_MEDIA_CSS = """
    /* Responsive */
    @media (max-width: 960px) {
      .home-grid, .report-grid { grid-template-columns: minmax(0, 1fr); }
      .archive-layout { grid-template-columns: minmax(0, 1fr); }
      .toc { position: static; }
      .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .facts div { border-bottom: 1px solid var(--rule); }
      /* An odd last cell spans the row instead of leaving half of it empty. */
      .facts div:last-child:nth-child(odd) { grid-column: 1 / -1; }
    }
    @media (max-width: 640px) {
      body { font-size: 15px; }
      .wrap { padding: 0 16px; }
      h1 { font-size: 24px; }
      /* One row on phones: the mark stays, the name is kept for screen readers only. */
      .utility .wrap { min-height: 52px; gap: 10px; }
      .brand-unit, .brand-sep { display: none; }
      .brand-name { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
      .controls { gap: 6px; }
      .seg button { padding: 6px 9px; }
      .primary-nav ul { overflow-x: auto; }
      .primary-nav a { padding: 11px 10px; }
      .panel-head, .panel-body { padding-left: 16px; padding-right: 16px; }
      .panel-head { flex-direction: column; align-items: flex-start; gap: 4px; }
      .facts div { padding: 10px 16px; }
      .cols { grid-template-columns: minmax(0, 1fr); }
      .cols { gap: 10px; padding: 12px 16px 16px; }
      .col { border: 0; }
      .tip-body { left: auto; right: 0; max-width: calc(100vw - 32px); }
      .toc { display: none; }
      /* Tables become stacked label/value rows; no horizontal scrolling */
      table.stack thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
      table.stack, table.stack tbody, table.stack tr, table.stack td, table.stack th { display: block; width: 100%; }
      table.stack tr { border-bottom: 1px solid var(--rule); padding: 8px 0; }
      table.stack tbody tr:last-child { border-bottom: 0; }
      table.stack td, table.stack th { border: 0; padding: 4px 16px; text-align: left; }
      table.stack td[data-h]::before { content: attr(data-h); display: block; font-size: 11.5px; color: var(--ink-3); letter-spacing: .03em; }
      html[data-locale="en"] table.stack td[data-h-en]::before { content: attr(data-h-en); }
      td.num { text-align: left; }
      footer .wrap { grid-template-columns: minmax(0, 1fr); }
      .actions .btn { width: 100%; justify-content: center; }
    }
    @media print {
      .utility .controls, .primary-nav, .skip-link, .toc { display: none; }
      body { background: #fff; }
    }
    @media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
"""


METHOD_DOC_URL = (
    "https://github.com/QuantStrategyLab/QuantAdvisorResearch/blob/main/docs/system-design.md"
)
METHOD_DOC_URL_EN = (
    "https://github.com/QuantStrategyLab/QuantAdvisorResearch/blob/main/docs/system-design.md"
)
MAIN_SITE_URL = "/"

CADENCE_LABELS_EN = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}

_HORIZON_I18N = {
    "long": (("长线", "Long"), ("1–3 年", "1–3 years")),
    "medium": (("中线", "Medium"), ("2–12 周", "2–12 weeks")),
    "short": (("短线", "Short"), ("1–10 个交易日", "1–10 trading days")),
}

_CHECK_NAME_PAIRS = {
    "political_events": ("政策 / 新闻事件", "Political events"),
    "political_watchlist": ("政策观察名单", "Political watchlist"),
    "ai_signal": ("AI 研究信号", "AI research signal"),
    "theme_momentum": ("主题动量快照", "Theme momentum snapshot"),
    "market_confirmation": ("市场确认", "Market confirmation"),
}

_STATUS_BADGES = {
    "available": ("b-ok", "可用", "Available"),
    "missing": ("b-bad", "缺失", "Missing"),
    "stale": ("b-warn", "过期", "Stale"),
    "invalid": ("b-bad", "无效 / 不可用", "Invalid / unavailable"),
    "unknown": ("b-unk", "未知", "Unknown"),
    "unverified": ("b-info", "未核验", "Unverified"),
}

_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

SITE_SCRIPT_JS = """
(function () {
  var root = document.documentElement;
  function store(k, v) {
    try {
      if (v === undefined) return localStorage.getItem(k);
      localStorage.setItem(k, v);
    } catch (e) { return null; }
  }
  var locale = store("qar.locale") || "zh-CN";
  var theme = store("qar.theme") || "auto";
  if (locale !== "en") locale = "zh-CN";
  if (["auto", "light", "dark"].indexOf(theme) < 0) theme = "auto";

  function apply() {
    root.setAttribute("data-locale", locale);
    root.setAttribute("lang", locale);
    root.setAttribute("data-theme", theme);
    var key = locale === "en" ? "en" : "zh";
    var t = root.getAttribute("data-title-" + key);
    if (t) document.title = t;
    document.querySelectorAll("[data-aria-zh]").forEach(function (el) {
      el.setAttribute("aria-label", el.getAttribute("data-aria-" + key));
    });
    document.querySelectorAll("[data-set-locale]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-set-locale") === locale));
    });
    document.querySelectorAll("[data-set-theme]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-set-theme") === theme));
    });
  }
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-set-locale],[data-set-theme]");
    if (!b) return;
    if (b.hasAttribute("data-set-locale")) {
      locale = b.getAttribute("data-set-locale");
      store("qar.locale", locale);
    } else {
      theme = b.getAttribute("data-set-theme");
      store("qar.theme", theme);
    }
    apply();
  });
  apply();
  document.querySelectorAll(".controls[hidden]").forEach(function (c) { c.hidden = false; });

  /* Tips open on hover/focus in CSS; a tap toggles the same state here. */
  document.addEventListener("click", function (ev) {
    var tip = ev.target.closest(".tip");
    document.querySelectorAll(".tip[data-open]").forEach(function (openTip) {
      if (openTip !== tip) {
        openTip.removeAttribute("data-open");
        openTip.setAttribute("aria-expanded", "false");
      }
    });
    if (!tip) return;
    var open = tip.hasAttribute("data-open");
    if (open) { tip.removeAttribute("data-open"); } else { tip.setAttribute("data-open", ""); }
    tip.setAttribute("aria-expanded", open ? "false" : "true");
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      document.querySelectorAll(".tip[data-open]").forEach(function (tip) {
        tip.removeAttribute("data-open");
        tip.setAttribute("aria-expanded", "false");
      });
      return;
    }
    if (ev.key !== "Enter" && ev.key !== " ") return;
    var focused = document.activeElement;
    if (!focused || !focused.classList || !focused.classList.contains("tip")) return;
    ev.preventDefault();
    var open = focused.hasAttribute("data-open");
    if (open) { focused.removeAttribute("data-open"); } else { focused.setAttribute("data-open", ""); }
    focused.setAttribute("aria-expanded", open ? "false" : "true");
  });

  /* The static text always states the expiry instant; JS only adds the state. */
  function updateExpiry() {
    var now = Date.now();
    document.querySelectorAll("[data-expires]").forEach(function (el) {
      var exp = Date.parse(el.getAttribute("data-expires"));
      if (isNaN(exp)) return;
      var expired = now > exp;
      document.querySelectorAll("[data-when-expired]").forEach(function (n) { n.hidden = !expired; });
      document.querySelectorAll("[data-when-current]").forEach(function (n) { n.hidden = expired; });
    });
  }
  updateExpiry();
  window.setInterval(updateExpiry, 1000);
  document.addEventListener("visibilitychange", updateExpiry);
})();
"""

_PAGE_CSS = {"latest": INDEX_PAGE_CSS, "archive": ARCHIVE_PAGE_CSS, "": REPORT_PAGE_CSS}


def _t(zh: Any, en: Any) -> str:
    """Bilingual UI string. Both arguments are HTML-escaped here, never by callers."""
    return (
        f'<span data-l="zh" lang="zh-CN">{html.escape(str(zh))}</span>'
        f'<span data-l="en" lang="en">{html.escape(str(en))}</span>'
    )


def _not_recorded(zh: str = "未记录", en: str = "Not recorded") -> str:
    return f'<span class="none">{_t(zh, en)}</span>'


def _tip(
    label_zh: str,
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
        f'<span class="tip-label">{_t(label_zh, label_en)}</span>'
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


_PROVENANCE_LABELS = {
    "political_events": ("政策 / 新闻事件", "Political events"),
    "political_watchlist": ("政策观察名单", "Political watchlist"),
    "ai_signal": ("AI 研究信号", "AI research signal"),
    "theme_momentum": ("主题动量快照", "Theme momentum snapshot"),
    "market_confirmation": ("市场确认", "Market confirmation"),
}
_PROVENANCE_RANK = {"ok": 0, "unknown": 1, "stale": 2, "failed": 3}
_PROVENANCE_WINDOW_DAYS = 40


def _provenance_state(report: dict[str, Any], name: str) -> str:
    """Worst recorded state for one source; never invent an unrecorded status."""
    state = "ok"
    freshness = report.get("freshness")
    entry = freshness.get(name) if isinstance(freshness, dict) else None
    if isinstance(entry, dict):
        reason = str(entry.get("reason") or "")
        if entry.get("present") is False or entry.get("valid") is False:
            state = "stale" if reason in {"expired", "stale", "stale_as_of"} else "failed"
        elif reason and reason not in {"fresh", "legacy_expiry_compatibility"}:
            state = "stale" if "stale" in reason or "expired" in reason else "failed"
        else:
            checked = _parse_date(entry.get("as_of")) or _parse_date(entry.get("generated_at"))
            report_day = _parse_date(report.get("as_of"))
            if checked and report_day and (report_day - checked).days > _PROVENANCE_WINDOW_DAYS:
                state = "stale"

    checks = report.get("input_checks")
    if isinstance(checks, list):
        for item in checks:
            if not isinstance(item, dict) or item.get("name") != name:
                continue
            status = str(item.get("status") or "unknown")
            if status in {"missing", "invalid"}:
                state = "failed" if _PROVENANCE_RANK["failed"] > _PROVENANCE_RANK[state] else state
            elif status == "stale":
                state = "stale" if _PROVENANCE_RANK["stale"] > _PROVENANCE_RANK[state] else state
            elif status in {"unknown", "unverified"} and state == "ok":
                state = "unknown"
            checked = _parse_date(item.get("as_of"))
            report_day = _parse_date(report.get("as_of"))
            if (
                status == "available"
                and checked
                and report_day
                and (report_day - checked).days > _PROVENANCE_WINDOW_DAYS
            ):
                state = "stale" if _PROVENANCE_RANK["stale"] > _PROVENANCE_RANK[state] else state
    return state


def _provenance_strip(report: dict[str, Any]) -> str:
    """Render recorded freshness only; an absent source field shows nothing."""
    names: list[str] = []
    freshness = report.get("freshness")
    if isinstance(freshness, dict):
        # Freshness keys are declared upstream sources; show an unlabelled one
        # under its own key rather than hiding it from the strip.
        names.extend(str(name) for name in freshness)
    checks = report.get("input_checks")
    if isinstance(checks, list):
        # Unknown check names may be internal resource identifiers, so only
        # display the ones with a public label.
        names.extend(
            str(item.get("name"))
            for item in checks
            if isinstance(item, dict)
            and str(item.get("name")) in _PROVENANCE_LABELS
        )
    names = list(dict.fromkeys(names))
    if not names:
        return ""

    items = []
    for name in names:
        state = _provenance_state(report, name)
        zh, en = _PROVENANCE_LABELS.get(name, (name, name))
        items.append(
            f'<li class="prov-item prov-{state} is-{state}" data-state="{state}">'
            f'<span class="prov-dot" aria-hidden="true"></span>'
            f'<span class="prov-label">{_t(zh, en)}</span></li>'
        )
    checked = _format_utc_minute(report.get("generated_at"))
    check_tip = ""
    if checked:
        check_tip = _tip(
            "检查时间",
            "Check time",
            _t("报告生成于 ", "Report generated at ")
            + f'<span class="num">{html.escape(checked)}</span>',
            extra_class="prov-check",
        )
    return (
        '<div class="provenance" role="note" data-aria-zh="数据新鲜度" data-aria-en="Data freshness" '
        'aria-label="数据新鲜度">'
        '<div class="wrap">'
        '<span class="prov-window">'
        f'{_t(f"{_PROVENANCE_WINDOW_DAYS} 天数据新鲜度", f"{_PROVENANCE_WINDOW_DAYS}-day data freshness")}</span>'
        f'<ul class="prov-list">{"".join(items)}</ul>'
        f"{check_tip}"
        "</div></div>"
    )


def _cadence_html(report: dict[str, Any]) -> str:
    cadence = str(report.get("cadence", ""))
    return _t(cadence_label(report), CADENCE_LABELS_EN.get(cadence, cadence.title()))


_ISSUE_MONTHS_EN = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

# How one step between issues is named in the trend end labels.
_TREND_PERIODS = {
    "daily": ("天", "day", "days"),
    "weekly": ("周", "week", "weeks"),
    "monthly": ("个月", "month", "months"),
}


def _issue_date_texts(value: Any) -> tuple[str, str]:
    """Recorded report date in the masthead's two locale formats."""
    day = _parse_date(value)
    if day is None:
        text = str(value or "").strip()
        return text, text
    return (
        f"{day.year} 年 {day.month} 月 {day.day} 日",
        f"{_ISSUE_MONTHS_EN[day.month - 1]} {day.day}, {day.year}",
    )


def issue_number(report: dict[str, Any], reports: list[dict[str, Any]] | None = None) -> int | None:
    """1-based position among published reports of the same cadence, oldest first.

    Returns None when the caller has no full report list or the report is not in
    it: a missing number is never guessed.
    """
    if not reports:
        return None
    cadence = str(report.get("cadence", ""))
    as_of = str(report.get("as_of", ""))
    same_cadence = [
        item
        for item in reports
        if isinstance(item, dict) and str(item.get("cadence", "")) == cadence
    ]
    same_cadence.sort(key=lambda item: str(item.get("as_of", "")))
    for position, item in enumerate(same_cadence, start=1):
        if item is report or (as_of and str(item.get("as_of", "")) == as_of):
            return position
    return None


def render_issue_masthead(report: dict[str, Any], *, reports: list[dict[str, Any]] | None = None) -> str:
    """Issue line at the top of a report page or the index lead.

    Without the full published list only cadence and date are shown.
    """
    number = issue_number(report, reports)
    cadence = str(report.get("cadence", ""))
    cadence_zh = CADENCE_LABELS_ZH.get(cadence, cadence.title())
    cadence_en = CADENCE_LABELS_EN.get(cadence, cadence.title())
    date_zh, date_en = _issue_date_texts(report.get("as_of"))
    zh_parts = [f"第 {number} 期"] if number else []
    en_parts = [f"Issue {number}"] if number else []
    zh_parts.extend(part for part in (cadence_zh, date_zh) if part)
    en_parts.extend(part for part in (cadence_en, date_en) if part)
    if not zh_parts:
        return ""
    return (
        '<p class="issue-line">'
        f'<span data-l="zh" lang="zh-CN">{html.escape(" · ".join(zh_parts))}</span>'
        f'<span data-l="en" lang="en">{html.escape(" · ".join(en_parts))}</span>'
        "</p>"
    )


def _trend_history(
    report: dict[str, Any], reports: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    """Up to TREND_WINDOW same-cadence reports ending with this report."""
    if not reports:
        return []
    cadence = str(report.get("cadence", ""))
    as_of = str(report.get("as_of", ""))
    keyed: dict[str, dict[str, Any]] = {}
    for item in reports:
        if not isinstance(item, dict) or str(item.get("cadence", "")) != cadence:
            continue
        item_as_of = str(item.get("as_of", ""))
        if as_of and item_as_of and item_as_of > as_of:
            continue
        keyed[item_as_of] = item
    # The page being rendered supplies its own point, not a stale copy.
    keyed.pop(as_of, None)
    keyed[as_of] = report
    ordered = sorted(keyed.values(), key=lambda item: str(item.get("as_of", "")))
    return ordered[-TREND_WINDOW:]


def _trend_scores(
    report: dict[str, Any], reports: list[dict[str, Any]] | None, horizon: str
) -> list[float]:
    scores: list[float] = []
    for item in _trend_history(report, reports):
        summary = _horizon_summary(item)
        entry = summary.get(horizon) if isinstance(summary, dict) else None
        score = entry.get("max_score") if isinstance(entry, dict) else None
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            scores.append(max(0.0, min(1.0, float(score))))
    return scores


def _trend_threshold(report: dict[str, Any], horizon: str) -> float | None:
    summary = _horizon_summary(report)
    entry = summary.get(horizon) if isinstance(summary, dict) else None
    threshold = entry.get("threshold") if isinstance(entry, dict) else None
    if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
        return max(0.0, min(1.0, float(threshold)))
    return None


def _svg_number(value: float) -> str:
    return f"{value:g}"


def render_confidence_sparkline(
    report: dict[str, Any],
    horizon: str,
    *,
    reports: list[dict[str, Any]] | None = None,
) -> str:
    """Inline SVG of this horizon's best score over the last issues, or nothing."""
    scores = _trend_scores(report, reports, horizon)
    if len(scores) < TREND_MIN_POINTS:
        return ""
    threshold = _trend_threshold(report, horizon)
    count = len(scores)
    step = SPARKLINE_WIDTH / (count - 1)
    # Scale to the observed range (threshold included) so small moves stay visible.
    values = list(scores) + ([threshold] if threshold is not None else [])
    low, high = min(values), max(values)
    pad = max((high - low) * 0.15, 0.02)
    low, high = max(0.0, low - pad), min(1.0, high + pad)
    span = (high - low) or 1.0

    def y_of(value: float) -> float:
        return SPARKLINE_HEIGHT * (1.0 - (value - low) / span)

    points = " ".join(
        f"{_svg_number(index * step)},{_svg_number(y_of(score))}"
        for index, score in enumerate(scores)
    )
    threshold_line = ""
    threshold_attr = ""
    if threshold is not None:
        threshold_y = _svg_number(y_of(threshold))
        threshold_attr = f' data-threshold="{threshold:.2f}"'
        threshold_line = (
            f'<line class="sparkline-threshold" x1="0" y1="{threshold_y}" '
            f'x2="{_svg_number(SPARKLINE_WIDTH)}" y2="{threshold_y}" '
            f'stroke="var(--meter-threshold)" stroke-width="2" stroke-dasharray="3 3" '
            'vector-effect="non-scaling-stroke"></line>'
        )
    if threshold is not None:
        aria_zh = f"近 {count} 期最高分，门槛 {threshold:.2f}"
        aria_en = f"Best score over the last {count} issues, gate {threshold:.2f}"
    else:
        aria_zh = f"近 {count} 期最高分"
        aria_en = f"Best score over the last {count} issues"
    unit_zh, unit_singular, unit_plural = _TREND_PERIODS.get(
        str(report.get("cadence", "")), ("周", "week", "weeks")
    )
    left_zh = f"{count} {unit_zh}前"
    left_en = f"{count} {unit_singular if count == 1 else unit_plural} ago"
    return (
        f'<figure class="sparkline" data-points="{count}"{threshold_attr}>'
        f'<svg class="sparkline-svg" viewBox="0 0 {_svg_number(SPARKLINE_WIDTH)} '
        f'{_svg_number(SPARKLINE_HEIGHT)}" preserveAspectRatio="none" role="img" '
        f'aria-label="{html.escape(aria_zh, quote=True)}" '
        f'data-aria-zh="{html.escape(aria_zh, quote=True)}" '
        f'data-aria-en="{html.escape(aria_en, quote=True)}" focusable="false">'
        f"{threshold_line}"
        f'<polyline class="sparkline-line" points="{points}" fill="none" '
        'stroke="var(--meter-fill)" stroke-width="2" '
        'vector-effect="non-scaling-stroke"></polyline>'
        "</svg>"
        f'<figcaption class="sparkline-ends">'
        f'<span class="sparkline-start">{_t(left_zh, left_en)}</span>'
        f'<span class="sparkline-end">{_t("本期", "this issue")}</span>'
        "</figcaption></figure>"
    )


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


def _status_badge(css: str, zh: str, en: str, extra: str = "") -> str:
    return f'<span class="badge {css}"{extra}>{_t(zh, en)}</span>'


def _status_badge_for(status: Any) -> str:
    css, zh, en = _STATUS_BADGES.get(str(status), _STATUS_BADGES["unknown"])
    return _status_badge(css, zh, en)


def _sym(symbol: Any) -> str:
    return f'<span class="sym">{html.escape(str(symbol))}</span>'


def _horizon_summary(report: dict[str, Any]) -> dict[str, Any] | None:
    decisions = report.get("final_decisions")
    if not isinstance(decisions, dict):
        return None
    summary = decisions.get("horizon_summary")
    return summary if isinstance(summary, dict) else None


def _horizon_summary_cell(
    report: dict[str, Any], horizon: str, summary: dict[str, Any] | None = None
) -> str:
    summary = _horizon_summary(report) if summary is None else summary
    if summary is None:
        return ""
    entry = summary.get(horizon)
    if not isinstance(entry, dict):
        return _t("未评估", "Not evaluated")
    max_score = entry.get("max_score")
    if isinstance(max_score, (int, float)) and not isinstance(max_score, bool):
        score_html = f'<span class="num">{max_score:.2f}</span>'
    else:
        score_html = _t("未评估", "Not evaluated")
    threshold = entry.get("threshold")
    if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
        gate = f'<span class="gate">/ {_t("门槛", "gate")} <span class="num">{threshold:.2f}</span></span>'
        return f"{score_html} {gate}"
    return score_html


def _recorded_input_blockers(report: dict[str, Any]) -> str:
    """Expose known archive warnings without inventing missing input checks."""
    warnings = report.get("summary", {}).get("data_quality_warnings")
    if not isinstance(warnings, list):
        return ""
    messages = {
        "ai_signal_provenance_untrusted": (
            "AI 研究信号未通过来源校验，不能用于本期结论。",
            "AI signal provenance was not trusted; it cannot support this report's conclusions.",
        ),
        "theme_momentum_stale_as_of": (
            "主题动量数据早于本期报告允许的新鲜度窗口，不能用于本期结论。",
            "Theme momentum predates the report freshness window; it cannot support this report's conclusions.",
        ),
    }
    # Only fixed, known messages are public. Unknown diagnostics can contain
    # private source details and must never be echoed from an archived payload.
    items = "".join(f"<li>{_t(*message)}</li>" for code, message in messages.items() if code in warnings)
    if not items:
        return ""
    return (
        f'<ul>{items}</ul><p class="small muted">'
        + _t(
            "以上为报告已记录的输入问题，不代表完整输入检查；未记录的状态仍为未知。",
            "These recorded blockers do not establish complete input checks; unrecorded states remain unknown.",
        )
        + "</p>"
    )


def _check_summary(report: dict[str, Any]) -> str:
    checks = report.get("input_checks")
    if not isinstance(checks, list):
        return (
            '<p class="small muted">'
            + _t(
                "输入状态未记录（旧版报告格式）；不能视为输入完整。",
                "Input status not recorded (legacy report format); this does not mean inputs were complete.",
            )
            + "</p>"
            + _recorded_input_blockers(report)
        )
    counts: dict[str, int] = {}
    for item in checks:
        if isinstance(item, dict):
            status = str(item.get("status", "unknown"))
            counts[status] = counts.get(status, 0) + 1
    chips = " ".join(
        _status_badge(_STATUS_BADGES[status][0], f"{_STATUS_BADGES[status][1]} {counts[status]}",
                      f"{_STATUS_BADGES[status][2]} {counts[status]}")
        for status in ("available", "stale", "missing", "invalid", "unknown")
        if status in counts
    )
    if not chips:
        chips = _t("未声明输入检查", "No input checks declared")
    return f'<div class="small muted">{_t("输入检查", "Input checks")}</div><div class="check-summary">{chips}</div>'


def _facts_strip(report: dict[str, Any], *, status_html: str) -> str:
    as_of = str(report.get("as_of", ""))
    generated = _format_utc_minute(report.get("generated_at"))
    expires = _format_utc_minute(report.get("expires_at"))
    rows = [
        (_t("报告日期", "Report date"),
         f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time>'),
        (_t("频率", "Cadence"), _cadence_html(report)),
        (_t("生成时间", "Generated"),
         f'<span class="num">{html.escape(generated)}</span>' if generated else _not_recorded()),
        (_t("有效期至", "Valid until"),
         f'<span class="num">{html.escape(expires)}</span>' if expires
         else _not_recorded("未记录（旧版报告）", "Not recorded (legacy report)")),
        (_t("状态", "Status"), status_html),
    ]
    return '<dl class="facts">' + "".join(
        f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in rows
    ) + "</dl>"


def _theme_cell(report: dict[str, Any]) -> str:
    summary = report.get("summary")
    theme_ids = summary.get("top_theme_ids", []) if isinstance(summary, dict) else []
    text = format_theme_ids(theme_ids)
    if text == "无":
        return _t("无", "None")
    return f'<span lang="zh-CN">{html.escape(text)}</span>'


def render_site_mark() -> str:
    return (
        '<svg class="site-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false">'
        '<rect class="mark-plate" x="4" y="4" width="56" height="56" rx="12"></rect>'
        '<rect class="mark-bar" x="15" y="17" width="34" height="7" rx="1.5"></rect>'
        '<rect class="mark-bar" x="15" y="29" width="24" height="7" rx="1.5"></rect>'
        '<rect class="mark-bar-accent" x="15" y="41" width="14" height="7" rx="1.5"></rect>'
        '</svg>'
    )


def horizon_pick_score(pick: dict[str, Any], horizon: str) -> float:
    score = pick.get("horizon_scores", {}).get(horizon, {}).get("score")
    return float(score) if isinstance(score, (int, float)) else as_sortable_float(pick.get("combined_score"))


def as_sortable_float(value: Any) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def ranked_horizon_picks(final_picks: list[dict[str, Any]], horizon: str) -> list[dict[str, Any]]:
    primary_picks = [pick for pick in final_picks if pick.get("primary_horizon") == horizon]
    if horizon == "long" and not primary_picks:
        picks = [
            pick
            for pick in final_picks
            if pick.get("horizon_actions", {}).get(horizon) in {"recommend", "watch"}
        ]
    else:
        picks = primary_picks
    return sorted(picks, key=lambda pick: (-horizon_pick_score(pick, horizon), str(pick.get("symbol", ""))))


def horizon_display_meta(pick: dict[str, Any], horizon: str) -> tuple[str, str, float]:
    labels = {"short": "短线", "medium": "中线", "long": "长线"}
    windows = {"short": "1-10个交易日", "medium": "2-12周", "long": "1-3年"}
    if pick.get("primary_horizon") == horizon:
        label = str(pick.get("primary_horizon_label") or labels.get(horizon, ""))
        window = str(pick.get("primary_horizon_window") or windows.get(horizon, ""))
        score = as_sortable_float(pick.get("combined_score"))
        return label, window, score
    score = horizon_pick_score(pick, horizon)
    return labels.get(horizon, ""), windows.get(horizon, ""), score


def render_final_card(pick: dict[str, Any], *, rank: int, horizon: str) -> str:
    symbol = html.escape(str(pick.get("symbol", "")))
    name = html.escape(str(pick.get("name", "")))
    card_id = f"p-{horizon}-{symbol}"
    source_tag = '<span class="srclang" data-l="en" lang="en">Source text in Chinese</span>'

    def field(zh: str, en: str, text: Any) -> str:
        return (
            f"<dt>{_t(zh, en)}</dt><dd>{source_tag}"
            f'<span lang="zh-CN" style="display:block">{html.escape(str(text or ""))}</span></dd>'
        )

    return f"""
    <article class="pick" aria-labelledby="{card_id}">
      <div class="pick-head"><span class="rank">{_t(f"推荐 #{rank}", f"Pick #{rank}")}</span>
        <h3 class="pick-sym" id="{card_id}">{symbol}</h3></div>
      <p class="pick-name" lang="zh-CN">{name}</p>
      <dl>{field("公司背景", "Background", pick.get("business_summary", ""))}{field("推荐理由", "Rationale", pick.get("prospect_summary", ""))}{field("主要风险", "Key risks", pick.get("risk_summary", ""))}</dl>
    </article>
    """


def join_zh_items(items: list[str], *, limit: int = 5, empty: str = "暂无") -> str:
    cleaned = []
    seen = set()
    for item in items:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        cleaned.append(text)
        seen.add(text)
    if not cleaned:
        return empty
    visible = cleaned[:limit]
    suffix = "等" if len(cleaned) > limit else ""
    return "、".join(visible) + suffix


def displayed_horizon_symbols(report: dict[str, Any], horizon: str) -> list[str]:
    decisions = report.get("final_decisions", {})
    if not isinstance(decisions, dict):
        return []
    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    return [
        str(pick.get("symbol", "")).strip()
        for pick in ranked_horizon_picks(final_picks, horizon)
        if str(pick.get("symbol", "")).strip()
    ]


def format_horizon_conclusion(report: dict[str, Any]) -> str:
    parts = []
    for horizon, label, _window in HORIZON_COLUMNS:
        symbols = displayed_horizon_symbols(report, horizon)
        value = join_zh_items(symbols, empty="暂无稳定结论")
        parts.append(f"{label}：{value}")
    return "；".join(parts)


def format_momentum_factor_summary(report: dict[str, Any]) -> str:
    theme_momentum = report.get("theme_momentum", {})
    if not isinstance(theme_momentum, dict) or not theme_momentum.get("available"):
        if not index_inputs_verified(report):
            return "本期主题动量不可用，未形成主题排序。"
        return "本期暂无足够稳定的主题排序。"

    themes = [theme for theme in theme_momentum.get("top_themes", []) if isinstance(theme, dict)]
    theme_names = [theme_label(theme.get("theme_id"), theme.get("theme_name")) for theme in themes[:4]]
    sectors = [sector_label(theme.get("sector")) for theme in themes[:4]]
    sector_text = join_zh_items(sectors, limit=3, empty="暂无明确板块")
    theme_text = join_zh_items(theme_names, limit=4, empty="暂无明确主题")
    if sector_text == "暂无明确板块":
        return f"本期较突出的方向包括 {theme_text}。"
    return f"本期较突出的方向主要在{sector_text}板块，代表主题包括 {theme_text}。"


def format_report_takeaway(report: dict[str, Any]) -> str:
    has_long = bool(displayed_horizon_symbols(report, "long"))
    has_medium = bool(displayed_horizon_symbols(report, "medium"))
    has_short = bool(displayed_horizon_symbols(report, "short"))
    if has_long and has_medium and has_short:
        return "整体看，当前结论存在跨周期共振，后续重点观察趋势能否延续和风险事件变化。"
    if has_long and has_medium:
        return "整体看，当前结论更偏中长线，短线暂不强调，后续重点观察趋势能否延续和基本面兑现。"
    if has_medium:
        return "整体看，当前结论更偏中线，短线暂不强调，后续重点观察趋势能否延续和基本面兑现。"
    if has_long:
        return "整体看，当前信号更偏长线观察，短线和中线暂未形成稳定排序。"
    if has_short:
        return "整体看，当前只出现短线机会，持续性仍需要后续数据确认。"
    if not index_inputs_verified(report):
        return "整体看，本期输入不完整，此空结果不能解读为信号未达门槛；请查看下方输入状态。"
    if not _all_thresholds_checked(report):
        return "整体看，部分周期缺少排名证据，尚不能判断信号是否达到门槛。"
    return "整体看，当前暂未形成稳定系统结论，继续等待更清晰的主题和价格确认。"


def _all_thresholds_checked(report: dict[str, Any]) -> bool:
    return ranking_evidence_complete(report)


def _join_en_items(items: list[str], *, limit: int = 5, empty: str = "None") -> str:
    cleaned = []
    seen = set()
    for item in items:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        cleaned.append(text)
        seen.add(text)
    if not cleaned:
        return empty
    visible = cleaned[:limit]
    suffix = " et al." if len(cleaned) > limit else ""
    return ", ".join(visible) + suffix


def format_horizon_conclusion_en(report: dict[str, Any]) -> str:
    parts = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        symbols = displayed_horizon_symbols(report, horizon)
        label = _HORIZON_I18N[horizon][0][1]
        value = _join_en_items(symbols, empty="no stable conclusion")
        parts.append(f"{label}: {value}")
    return "; ".join(parts)


def format_momentum_factor_summary_en(report: dict[str, Any]) -> str:
    theme_momentum = report.get("theme_momentum", {})
    if not isinstance(theme_momentum, dict) or not theme_momentum.get("available"):
        if not index_inputs_verified(report):
            return "Theme momentum could not be used for ranking this period."
        return "No stable theme ranking is available this period."
    themes = [theme for theme in theme_momentum.get("top_themes", []) if isinstance(theme, dict)]
    names = [str(theme.get("theme_name") or theme.get("theme_id") or "") for theme in themes[:4]]
    sectors = [str(theme.get("sector") or "") for theme in themes[:4]]
    sector_text = _join_en_items(sectors, limit=3, empty="no clear sector")
    theme_text = _join_en_items(names, limit=4, empty="no clear theme")
    if sector_text == "no clear sector":
        return f"Notable directions this period included {theme_text}."
    return (
        f"Notable directions this period were mainly in {sector_text}, "
        f"with representative themes including {theme_text}."
    )


def format_report_takeaway_en(report: dict[str, Any]) -> str:
    has_long = bool(displayed_horizon_symbols(report, "long"))
    has_medium = bool(displayed_horizon_symbols(report, "medium"))
    has_short = bool(displayed_horizon_symbols(report, "short"))
    if has_long and has_medium and has_short:
        return "Overall, conclusions show cross-horizon agreement; watch whether the trend persists and how risk events evolve."
    if has_long and has_medium:
        return "Overall, conclusions lean medium-to-long term; the short horizon is not emphasised, and persistence depends on the trend and fundamentals."
    if has_medium:
        return "Overall, conclusions lean medium term; the short horizon is not emphasised, and persistence depends on the trend and fundamentals."
    if has_long:
        return "Overall, signals lean long term; short and medium horizons have no stable ranking."
    if has_short:
        return "Overall, only a short-horizon opportunity appears; persistence still needs confirmation from later data."
    if not index_inputs_verified(report):
        return "Overall, inputs are incomplete this period, so this empty result cannot be read as signals below the gate; see input status below."
    if not _all_thresholds_checked(report):
        return "Overall, ranking evidence is missing for one or more horizons, so whether signals met the gate remains unknown."
    return "Overall, the system has not formed a stable conclusion this period; wait for clearer theme and price confirmation."


def render_report_lead(report: dict[str, Any]) -> str:
    zh_lead = " ".join(
        [
            f"本期结论：{format_horizon_conclusion(report)}。",
            format_momentum_factor_summary(report),
            format_report_takeaway(report),
        ]
    )
    en_lead = " ".join(
        [
            f"This period: {format_horizon_conclusion_en(report)}.",
            format_momentum_factor_summary_en(report),
            format_report_takeaway_en(report),
        ]
    )
    return (
        f'<span data-l="zh" lang="zh-CN">{html.escape(zh_lead)}</span>'
        f'<span data-l="en" lang="en">{html.escape(en_lead)}</span>'
    )


def _horizon_themes_html(report: dict[str, Any]) -> str:
    summary = report.get("summary")
    theme_ids = summary.get("top_theme_ids", []) if isinstance(summary, dict) else []
    if not isinstance(theme_ids, list):
        theme_ids = []
    labels = [theme_label(theme_id) for theme_id in theme_ids if theme_label(theme_id)]
    if not labels:
        return f'<div class="hz-themes"><span class="none">{_t("无主题", "No themes")}</span></div>'
    tags = "".join(f'<span class="theme-tag">{html.escape(label)}</span>' for label in labels)
    return f'<div class="hz-themes">{tags}</div>'


def _confidence_meter(horizon: str, summary: dict[str, Any] | None) -> str:
    entry = summary.get(horizon) if isinstance(summary, dict) else None
    if not isinstance(entry, dict):
        return ""
    score = entry.get("max_score")
    threshold = entry.get("threshold")
    has_score = isinstance(score, (int, float)) and not isinstance(score, bool)
    has_threshold = isinstance(threshold, (int, float)) and not isinstance(threshold, bool)
    if not has_score and not has_threshold:
        return ""
    score_value = max(0.0, min(1.0, float(score))) if has_score else None
    threshold_value = max(0.0, min(1.0, float(threshold))) if has_threshold else None
    value_pct = f"{score_value * 100:g}%" if score_value is not None else "0%"
    threshold_pct = f"{threshold_value * 100:g}%" if threshold_value is not None else "100%"
    score_text = f"{score_value:.2f}" if score_value is not None else ""
    label_zh = f"置信度 {score_text}" if score_text else "置信度未评估"
    label_en = f"Confidence {score_text}" if score_text else "Confidence not evaluated"
    gate_value = f"{threshold_value:.2f}" if threshold_value is not None else ""
    gate_html = f'<span class="meter-gate">{_t("门槛", "Gate")} <span class="num">{gate_value}</span></span>' if gate_value else ""
    aria_now = f"{score_value:.3f}" if score_value is not None else "0"
    aria_zh = "置信度" if score_text else "置信度未评估"
    aria_en = "Confidence" if score_text else "Confidence not evaluated"
    style = f"--meter-value: {value_pct}; --meter-threshold: {threshold_pct}"
    return (
        f'<div class="meter" role="meter" aria-valuemin="0" aria-valuemax="1" '
        f'aria-valuenow="{aria_now}" data-aria-zh="{html.escape(aria_zh, quote=True)}" '
        f'data-aria-en="{html.escape(aria_en, quote=True)}" '
        f'aria-label="{html.escape(aria_zh, quote=True)}">'
        f'<div class="meter-head"><span class="meter-score">{_t(label_zh, label_en)}</span>{gate_html}</div>'
        f'<span class="meter-track" style="{style}">'
        f'<span class="meter-fill"></span>'
        f'<span class="meter-threshold"><span class="visually-hidden">'
        f'{_t("门槛标记", "Threshold mark")}</span></span>'
        "</span></div>"
    )


def render_final_decisions_html(
    report: dict[str, Any], *, reports: list[dict[str, Any]] | None = None
) -> str:
    decisions = report.get("final_decisions", {})
    if not decisions:
        return ""
    summary = _horizon_summary(report)
    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    columns = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        (zh_label, en_label), (zh_window, en_window) = _HORIZON_I18N[horizon]
        horizon_picks = ranked_horizon_picks(final_picks, horizon)
        cards = [
            render_final_card(pick, rank=index, horizon=horizon)
            for index, pick in enumerate(horizon_picks, start=1)
        ]
        body = "".join(cards)
        if not body:
            # Verified wording is itself a claim: it needs the same complete-input
            # predicate as the verified-empty notice, plus this horizon's evidence.
            if index_inputs_verified(report) and index_threshold_unmet(report, horizon):
                body = (
                    '<div class="hz-empty">'
                    f'<strong>{_t("已核验 · 空仓观望", "Verified: stay in cash")}</strong>'
                    f'<span class="hz-empty-note">'
                    f'{_t("没有候选达到门槛；保持观望，不是交易建议。", "No candidate cleared the gate; staying in cash is not a trade instruction.")}'
                    "</span></div>"
                )
            else:
                # Fresh inputs alone do not prove a candidate ranking was evaluated,
                # so an unverified or incomplete result stays conservative.
                body = (
                    f'<p class="empty-col">{_t("本期无推荐", "No recommendation this period")}'
                    f'<span class="reason">{_t("原因见下方输入状态。", "See input status below for the reason.")}</span></p>'
                )
        symbols = displayed_horizon_symbols(report, horizon)
        if symbols:
            conclusion = "".join(_sym(symbol) for symbol in symbols)
        elif index_threshold_unmet(report, horizon):
            conclusion = _t("暂无标的上榜", "No qualifying names")
        else:
            conclusion = _t("结论未形成", "No formed conclusion")
        scoreline = ""
        if summary is not None:
            scoreline = (
                f'<div class="scoreline">{_t("最高分：", "Max score: ")}'
                f"{_horizon_summary_cell(report, horizon, summary)}</div>"
            )
        columns.append(
            f"""
            <section class="col hz-card" aria-labelledby="h-{horizon}">
              <div class="col-head"><div class="hz-head"><h3 id="h-{horizon}">{_t(zh_label, en_label)}
                <span class="hz-window" style="display:inline">· {_t(zh_window, en_window)}</span></h3></div>
                <p class="hz-conclusion">{conclusion}</p>{scoreline}
                {_confidence_meter(horizon, summary)}
                {render_confidence_sparkline(report, horizon, reports=reports)}
                {_horizon_themes_html(report)}
              </div>
              <div class="col-body">{body}</div>
            </section>
            """
        )
    threshold_tip = _tip(
        "门槛说明",
        "Gate note",
        _t(
            "分数达到门槛本身不构成推荐。“未评估”不等于 0。",
            "Meeting the score gate alone is not a recommendation. “Not evaluated” is not zero.",
        ),
    )
    aside = _t(
        "仅列出最终公开推荐；观察名单与溢出候选不在此列",
        "Final public picks only; watchlist and overflow candidates are excluded",
    )
    return f"""
    <section class="panel section" id="conclusions" aria-labelledby="conclusions-h">
      <div class="panel-head"><h2 id="conclusions-h">{_t("按周期的最终结论", "Final conclusions by horizon")}</h2>
        <span class="aside">{aside}</span></div>
      <div class="cols">{''.join(columns)}</div>
      <div class="panel-body tips">{threshold_tip}</div>
    </section>
    """


def render_theme_first_candidates_html(report: dict[str, Any]) -> str:
    candidates = report.get("theme_first_candidates", [])
    if not candidates:
        return ""
    cards = []
    for candidate in candidates:
        theme_ids = format_candidate_theme_ids(candidate)
        primary_theme = theme_label(candidate.get("primary_theme_id"), candidate.get("primary_theme_name"))
        reasons = candidate.get("reasons", [])
        reason = reasons[0] if reasons else ""
        cards.append(
            f"""
            <article class="candidate-card">
              <header>
                <span class="rank">#{html.escape(str(candidate.get('rank', '')))}</span>
                <div>
                  <h3>{html.escape(str(candidate.get('symbol', '')))}</h3>
                  <p>{html.escape(str(candidate.get('industry_background', '')))}</p>
                </div>
              </header>
              <dl>
                <div><dt>主题</dt><dd>{html.escape(primary_theme)}</dd></div>
                <div><dt>动量强度</dt><dd>{html.escape(display_number(candidate.get('symbol_momentum_score')))}</dd></div>
                <div><dt>近3个月</dt><dd>{html.escape(display_percent(candidate.get('return_3m')))}</dd></div>
                <div><dt>事件证据</dt><dd>{html.escape(str(candidate.get('source_confirmation', '')))}</dd></div>
                <div><dt>当前结论</dt><dd>{html.escape(str(candidate.get('advisor_status', '')))}</dd></div>
              </dl>
              <p><strong>为什么入选：</strong>{html.escape(str(candidate.get('recommendation_summary') or reason))}</p>
              <p><strong>主要风险：</strong>{html.escape(str(candidate.get('risk_summary', '')))}</p>
              <p><strong>相关主题：</strong>{html.escape(theme_ids)}</p>
            </article>
            """
        )
    return f"""
    <section class="theme-candidates">
      <h2>主题候选（解释材料，不是最终推荐）</h2>
      <p><strong>用途：</strong>这里只解释哪些股票进入主题/动量候选池，公开页面默认只显示最终推荐。</p>
      <p><strong>怎么理解：</strong>这是非个性化模型股票池，不是买入清单；“暂无明确事件催化”表示该标的主要来自主题/动量排序，
      还没有足够稳定的新闻、政策或公司事件证据。</p>
      <div class="candidate-grid">{''.join(cards)}</div>
    </section>
    """


def render_theme_momentum_html(report: dict[str, Any]) -> str:
    theme_momentum = report.get("theme_momentum", {})
    if not theme_momentum.get("available"):
        return ""
    rows = []
    for theme in theme_momentum.get("top_themes", []):
        symbols = ", ".join(theme.get("top_symbols", [])) or "无"
        theme_name = theme_label(theme.get("theme_id"), theme.get("theme_name"))
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(theme.get('rank', '')))}</td>"
            f"<td>{html.escape(theme_name)}</td>"
            f"<td>{html.escape(sector_label(theme.get('sector', '')))}</td>"
            f"<td>{html.escape(display_number(theme.get('momentum_score')))}</td>"
            f"<td>{html.escape(display_percent(theme.get('breadth_3m')))}</td>"
            f"<td>{html.escape(symbols)}</td>"
            "</tr>"
        )
    return f"""
    <section class="theme-momentum">
      <h2>主题动量</h2>
      <p>研究用途主题排序，快照日期：{html.escape(str(theme_momentum.get('as_of', '')))}。
      主题动量只提示强主题和候选标的，不直接改变推荐评级。</p>
      <table>
        <thead><tr><th>排名</th><th>主题</th><th>板块</th><th>分数</th><th>3个月广度</th><th>代表标的</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </section>
    """

def _page_chrome(
    *,
    title_zh: str,
    title_en: str,
    current: str,
    body: str,
    crumbs: str = "",
    provenance: str = "",
) -> str:
    latest_attr = ' aria-current="page"' if current == "latest" else ""
    archive_attr = ' aria-current="page"' if current == "archive" else ""
    rss_attr = ' aria-current="page"' if current == "rss" else ""
    links = [
        f'<li><a href="index.html"{latest_attr}>{_t("最新", "Latest")}</a></li>',
        f'<li><a href="archive.html"{archive_attr}>{_t("归档", "Archive")}</a></li>',
        (
            f'<li>'
            f'<a data-l="zh" lang="zh-CN" href="{html.escape(METHOD_DOC_URL, quote=True)}"><span>方法说明</span><span class="ext" aria-hidden="true">↗</span></a>'
            f'<a data-l="en" lang="en" href="{html.escape(METHOD_DOC_URL_EN, quote=True)}"><span>Method</span><span class="ext" aria-hidden="true">↗</span></a>'
            f'</li>'
        ),
        f'<li><a href="feed.xml"{rss_attr}>RSS</a></li>',
    ]
    title_zh_attr = html.escape(title_zh, quote=True)
    title_en_attr = html.escape(title_en, quote=True)
    return f"""<!doctype html>
<html lang="zh-CN" data-locale="zh-CN" data-theme="auto" data-title-zh="{title_zh_attr}" data-title-en="{title_en_attr}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title_zh)}</title>
<link rel="icon" type="image/svg+xml" href="{SITE_ICON_FILENAME}">
<link rel="alternate" type="application/rss+xml" title="智慧投顾研究 RSS" href="feed.xml">
<style>{SITE_BASE_CSS}{_PAGE_CSS.get(current, REPORT_PAGE_CSS)}{SITE_MEDIA_CSS}</style>
</head>
<body>
<a class="skip-link" href="#content">{_t("跳至正文", "Skip to content")}</a>
<header class="masthead">
  <div class="utility"><div class="wrap">
    <a class="brand" href="index.html">
      {render_site_mark()}
      <span class="brand-name">QuantStrategyLab</span><span class="brand-sep"></span>
      <span class="brand-unit">{_t("智慧投顾研究", "Advisory Research")}</span>
    </a>
    <div class="controls" hidden>
      <div class="seg" role="group" data-aria-zh="语言" data-aria-en="Language" aria-label="语言">
        <button type="button" data-set-locale="zh-CN" lang="zh-CN" aria-pressed="false">中文</button><button type="button" data-set-locale="en" lang="en" aria-pressed="false">EN</button>
      </div>
      <div class="seg" role="group" data-aria-zh="显示主题" data-aria-en="Colour theme" aria-label="显示主题">
        <button type="button" data-set-theme="auto" aria-pressed="false">{_t("自动", "Auto")}</button><button type="button" data-set-theme="light" aria-pressed="false">{_t("浅色", "Light")}</button><button type="button" data-set-theme="dark" aria-pressed="false">{_t("深色", "Dark")}</button>
      </div>
    </div>
  </div></div>
  <nav class="primary-nav" data-aria-zh="站点导航" data-aria-en="Site navigation" aria-label="站点导航"><div class="wrap"><ul>{''.join(links)}</ul></div></nav>
  <div class="research-strip"><div class="wrap">
    <span><b>{_t("仅供研究", "RESEARCH ONLY")}</b></span>
    <span>{_t("非个性化模型研究输出，不构成投资建议，不提供交易或账户服务。", "Non-personalised model research output. Not investment advice. No trading or account services.")}</span>
  </div></div>
  {provenance}
</header>
<main id="content" tabindex="-1"><div class="wrap">
{crumbs}{body}
</div></main>
<footer class="site-footer"><div class="wrap">
  <div class="disclaimer" id="disclaimer">
    <p><strong>{_t("免责声明", "Disclaimer")}</strong></p>
    <p>{_t("投资有风险。本站内容为模型研究输出，面向公众、非个性化，不构成投资建议、要约或任何收益承诺。过往研究结论不代表未来表现。", "Investing involves risk. Content on this site is model research output for a general audience. It is not personalised, and it is not investment advice, an offer, or a promise of returns. Past research conclusions do not indicate future results.")}</p>
    <p>{_t("报告在有效期后不再作为当前结论；历史报告仅供查阅。", "A report is no longer a current conclusion after its expiry time; past reports are kept for reference only.")}</p>
  </div>
  <ul>
    <li><a href="index.html">{_t("最新报告", "Latest report")}</a></li>
    <li><a href="archive.html">{_t("历史归档", "Archive")}</a></li>
    <li><a data-l="zh" lang="zh-CN" href="{METHOD_DOC_URL}">方法说明（系统设计文档，中文）</a><a data-l="en" lang="en" href="{METHOD_DOC_URL_EN}">Method (system design document)</a></li>
    <li><a href="feed.xml">{_t("RSS 订阅", "RSS feed")}</a></li>
    <li><a href="{MAIN_SITE_URL}">{_t("QuantStrategyLab 主站", "QuantStrategyLab Home")}</a></li>
  </ul>
</div></footer>
<script>{SITE_SCRIPT_JS}</script>
</body>
</html>
"""


def _row_state_class(status: Any) -> str:
    text = str(status or "unknown")
    if text == "stale":
        return "row-stale"
    if text in {"missing", "invalid"}:
        return "row-excluded"
    if text in {"unknown", "unverified"}:
        return "row-unknown"
    return ""


def _input_checks_section(report: dict[str, Any]) -> str:
    checks = report.get("input_checks")
    if not isinstance(checks, list):
        blockers = _recorded_input_blockers(report)
        if not blockers:
            return ""
        return (
            '<section class="panel section" id="inputs" aria-labelledby="inputs-h">'
            f'<div class="panel-head"><h2 id="inputs-h">{_t("输入状态", "Input status")}</h2></div>'
            f'<div class="panel-body">{blockers}</div></section>'
        )
    rows = []
    for item in checks:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", ""))
        known_name = _CHECK_NAME_PAIRS.get(name)
        if known_name is None:
            # Unknown check names may be internal resource identifiers.  Show a
            # generic label and never echo the raw value in public HTML.
            name_zh, name_en = "其他输入", "Other inputs"
            code_html = ""
        else:
            name_zh, name_en = known_name
            code_html = f' <code>{html.escape(name)}</code>'
        status = str(item.get("status", "unknown"))
        detail = str(item.get("detail", ""))
        as_of = item.get("as_of")
        if as_of:
            date_html = (
                f'<time datetime="{html.escape(str(as_of), quote=True)}">'
                f"{html.escape(str(as_of))}</time>"
            )
        else:
            date_html = _not_recorded()
        row_class = _row_state_class(status)
        row_attr = f' class="{row_class}"' if row_class else ""
        rows.append(
            f'<tr{row_attr}><th scope="row" data-h="输入"><span>{_t(name_zh, name_en)}</span>'
            f'{code_html}</th>'
            f'<td class="status-cell" data-h="状态" data-h-en="Status">{_status_badge_for(status)}</td>'
            f'<td class="num" data-h="数据日期" data-h-en="Data as of">{date_html}</td>'
            f'<td data-h="说明（来源原文）" data-h-en="Detail (source code)"><code>{html.escape(detail)}</code></td></tr>'
        )
    if rows:
        table = (
            '<table class="stack evidence-table"><thead><tr>'
            f'<th scope="col">{_t("输入", "Input")}</th><th scope="col">{_t("状态", "Status")}</th>'
            f'<th scope="col" class="num">{_t("数据日期", "Data as of")}</th>'
            f'<th scope="col">{_t("说明", "Detail")}</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        table = f'<div class="panel-body muted">{_t("未声明输入检查。", "No input checks were declared.")}</div>'
    # The conservative empty state points here, so open the evidence when the
    # page's own inputs are not fully verified.
    open_attr = "" if index_inputs_verified(report) else " open"
    return f"""
    <details class="panel evidence section" id="inputs"{open_attr}>
      <summary><span class="panel-title" id="inputs-h">{_t("输入状态", "Input status")}</span>
        <span class="aside">{_t("证据表", "Evidence table")}</span></summary>
      {table}
      <div class="legend small muted">{_t("“可用”对 CSV 输入表示已成功解析，不代表已核验新鲜度。未记录的日期不会用报告日期代替。", "“Available” for CSV inputs means parsed, not freshness-verified. Unrecorded dates are never replaced with the report date.")}</div>
    </details>
    """


def _sources_section(report: dict[str, Any]) -> str:
    sources = report.get("sources")
    if not isinstance(sources, list):
        return ""
    if sources:
        rows = []
        for item in sources:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url", ""))
            source_type = str(item.get("type", ""))
            status = str(item.get("status", "unknown"))
            fetched = _format_utc_minute(item.get("fetched_at"))
            fetched_html = (
                f'<span class="num">{html.escape(fetched)}</span>' if fetched
                else _not_recorded("未抓取", "Not fetched")
            )
            row_class = _row_state_class(status)
            row_attr = f' class="{row_class}"' if row_class else ""
            rows.append(
                f'<tr{row_attr}>'
                f'<td data-h="链接" data-h-en="Link"><a class="src-url" '
                f'href="{html.escape(url, quote=True)}" rel="nofollow noopener noreferrer">'
                f"{html.escape(url)}</a></td>"
                f'<td data-h="类型" data-h-en="Type"><code>{html.escape(source_type)}</code></td>'
                f'<td class="status-cell" data-h="状态" data-h-en="Status">{_status_badge_for(status)}</td>'
                f'<td class="num" data-h="抓取时间" data-h-en="Fetched">{fetched_html}</td></tr>'
            )
        table = (
            '<table class="stack"><thead><tr>'
            f'<th scope="col">{_t("链接", "Link")}</th><th scope="col">{_t("类型", "Type")}</th>'
            f'<th scope="col">{_t("状态", "Status")}</th><th scope="col">{_t("抓取时间", "Fetched")}</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        table = f'<div class="panel-body muted">{_t("本期输入未声明来源链接。", "No source links were declared by this period’s inputs.")}</div>'
    return f"""
    <section class="panel section" id="sources" aria-labelledby="sources-h">
      <div class="panel-head"><h2 id="sources-h">{_t("来源链接", "Source links")}</h2></div>
      {table}
      <div class="legend small muted">{_t("链接由输入数据声明；列出链接不代表已抓取或核验其内容，也不代表穷尽全部上游证据。", "Links are declared by input data. Listing a link does not mean it was retrieved or verified, nor that the list covers all upstream evidence.")}</div>
    </section>
    """


def _method_disclaimer_section() -> str:
    method_note = _t(
        "结论来自主题动量、市场确认与政策 / 新闻证据的模型组合；完整方法、样本期与免责声明见方法说明。",
        "Conclusions combine theme momentum, market confirmation and policy/news evidence; "
        "the full method, sample period and disclaimer are in the method documentation.",
    )
    visible_line = _t(
        "本报告为非个性化研究输出，不构成投资建议；方法与免责声明见本节。",
        "This report is non-personalised research output and not investment advice; "
        "the method and disclaimer are in this section.",
    )
    return f"""
    <section class="panel section" id="disclaimer-sec" aria-labelledby="disc-h">
      <div class="panel-head"><h2 id="disc-h">{_t("方法与免责声明", "Method and disclaimer")}</h2></div>
      <div class="panel-body">
        <p class="method-line small muted">{visible_line}</p>
        <div class="tips">
          {_tip("方法说明", "Method", method_note)}
          <a class="method-link" href="{html.escape(METHOD_DOC_URL, quote=True)}" data-l="zh" lang="zh-CN">方法说明</a>
          <a class="method-link" href="{html.escape(METHOD_DOC_URL_EN, quote=True)}" data-l="en" lang="en">Method documentation</a>
          {_tip(
              "免责声明",
              "Disclaimer",
              _t(
                  "本报告为非个性化研究输出，不构成投资建议，不包含仓位、配置比例或收益承诺。",
                  "This report is non-personalised research output. It is not investment advice and contains no position sizes, allocations or return promises.",
              ),
          )}
        </div>
      </div></section>
    """


def render_report_html(
    report: dict[str, Any],
    *,
    reports: list[dict[str, Any]] | None = None,
    published_at: str | None = None,
) -> str:
    cadence = str(report.get("cadence", ""))
    cadence_zh = cadence_label(report)
    cadence_en = CADENCE_LABELS_EN.get(cadence, cadence.title())
    as_of = str(report.get("as_of", ""))
    title_zh = f"智慧投顾研究{cadence_zh}复盘 - {as_of}"
    title_en = f"Advisory Research {cadence_en} Review - {as_of}"
    crumbs = (
        '<nav class="crumbs" data-aria-zh="页面路径" data-aria-en="Breadcrumb" aria-label="页面路径">'
        f'<a href="index.html">{_t("首页", "Home")}</a> / '
        f'<a href="archive.html">{_t("归档", "Archive")}</a> / '
        f'<span aria-current="page">{html.escape(as_of)} {_cadence_html(report)}</span></nav>'
    )
    expires_text = str(report.get("expires_at") or "").strip()
    if expires_text:
        expires_attr = html.escape(expires_text, quote=True)
        expires_day = expires_text[:10]
        status = (
            f'<span data-expires="{expires_attr}"></span>'
            + _status_badge("b-ok", "当前有效", "Current", " data-when-current hidden")
            + _status_badge("b-warn", "已过期", "Expired", " data-when-expired hidden")
            + f'<noscript>{_status_badge("b-unk", "见有效期", "See validity")}</noscript>'
        )
        banner = (
            '<div class="notice n-warn" role="note" data-when-expired hidden>'
            f'<p><strong>{_t("此报告已过期。", "This report has expired.")}</strong></p>'
            f'<p>{_t(f"有效期至 {expires_day}；此后不再作为当前公开结论，仅供历史查阅。", f"It was valid until {expires_day}. It is no longer a current public conclusion and is kept for reference only.")} '
            f'<a href="index.html">{_t("查看最新报告", "See the latest report")}</a></p></div>'
        )
    else:
        status = _status_badge("b-unk", "有效期未记录", "Expiry not recorded")
        banner = (
            '<div class="notice" role="note">'
            f'<p><strong>{_t("旧版报告格式（v5）。", "Legacy report format (v5).")}</strong></p>'
            f'<p>{_t("此报告未记录有效期、输入检查和来源列表。缺少这些字段不代表输入完整或报告仍然有效。", "This report does not record an expiry time, input checks or a source list. Their absence does not mean inputs were complete or that the report is still current.")}</p>'
            '</div>'
        )
    toc_items = [
        ("summary", _t("摘要", "Summary")),
        ("conclusions", _t("按周期的最终结论", "Final conclusions by horizon")),
    ]
    if isinstance(report.get("input_checks"), list) or _recorded_input_blockers(report):
        toc_items.append(("inputs", _t("输入状态", "Input status")))
    if isinstance(report.get("sources"), list):
        toc_items.append(("sources", _t("来源链接", "Source links")))
    toc_items.append(("disclaimer-sec", _t("方法与免责声明", "Method and disclaimer")))
    toc = "".join(f'<li><a href="#{anchor}">{label}</a></li>' for anchor, label in toc_items)
    contract_version = str(
        report.get("contract_version") or f"model_recommendations.v{report.get('schema_version', '')}"
    )
    research = has_research_sections(report)
    summary_lead = (
        html.escape("Research screens only. " + DISCLAIMER + ".") if research else render_report_lead(report)
    )
    empty_conclusion = "" if research else render_index_empty_conclusion(report)
    conclusions_html = (
        render_research_html(report, published_at=published_at)
        if research
        else render_final_decisions_html(report, reports=reports)
    )
    summary_panel = f"""
        <section class="panel" id="summary" aria-labelledby="summary-h">
          <div class="panel-head" style="border-bottom:0"><h2 id="summary-h">{_t("摘要", "Summary")}</h2>
            <span class="aside mono">{html.escape(contract_version)}</span></div>
          <div class="panel-body" style="padding-top:0"><p class="lead">{summary_lead}</p></div>
          {empty_conclusion}
          {_facts_strip(report, status_html=status)}
        </section>
    """
    body = f"""<div class="report-grid">
      <div class="side">
        <nav class="panel toc" data-aria-zh="本页目录" data-aria-en="On this page" aria-label="本页目录">
          <div class="panel-head"><h2 style="font-size:15px">{_t("本页目录", "On this page")}</h2></div>
          <ol>{toc}</ol></nav>
        <aside class="panel archive-sidebar" aria-labelledby="archive-side-h">
          <h2 id="archive-side-h">{_t("归档", "Archive")}</h2>
          <ul>
            <li><a href="archive.html">{_t("全部历史报告", "All reports")}</a></li>
            <li><a href="feed.xml">{_t("RSS 订阅", "RSS feed")}</a></li>
          </ul>
        </aside>
      </div>
      <article>
        {render_issue_masthead(report, reports=reports)}
        <p class="overline">{_cadence_html(report)} {_t("研究复盘", "research review")}</p>
        <h1>{_t(f"智慧投顾研究{cadence_zh}复盘", f"Advisory Research — {cadence_en} Review")}</h1>
        {banner}
        {summary_panel}
        {conclusions_html}
        {_input_checks_section(report)}
        {_sources_section(report)}
        {_method_disclaimer_section()}
      </article></div>"""
    return _page_chrome(
        title_zh=title_zh,
        title_en=title_en,
        current="",
        body=body,
        crumbs=crumbs,
        provenance=_provenance_strip(report),
    )


def horizon_summary_symbols(report: dict[str, Any], horizon: str) -> list[str]:
    decisions = report.get("final_decisions", {})
    buckets = decisions.get("horizon_buckets", {}) if isinstance(decisions, dict) else {}
    primary_symbols = [str(symbol) for symbol in buckets.get(horizon, [])]
    if primary_symbols:
        return primary_symbols

    final_picks = [pick for pick in decisions.get("recommendations", []) if isinstance(pick, dict)]
    secondary_picks = [
        pick
        for pick in final_picks
        if pick.get("horizon_actions", {}).get(horizon) in {"recommend", "watch"}
    ]
    return [
        str(pick.get("symbol", ""))
        for pick in sorted(
            secondary_picks,
            key=lambda item: (-horizon_pick_score(item, horizon), str(item.get("symbol", ""))),
        )
        if str(pick.get("symbol", ""))
    ]


def format_horizon_summary(report: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    return [
        (horizon, label, window, horizon_summary_symbols(report, horizon))
        for horizon, label, window in HORIZON_COLUMNS
    ]


def render_symbol_tags(symbols: list[str], *, empty_label: str = "暂无") -> str:
    if not symbols:
        return f'<span class="none">{html.escape(empty_label)}</span>'
    return "".join(_sym(symbol) for symbol in symbols)


def render_horizon_snapshot(report: dict[str, Any], *, linked: bool = False) -> str:
    href = html.escape(report_filename(report), quote=True)
    cells = []
    for horizon, _label, _window, symbols in format_horizon_summary(report):
        (zh_label, en_label), _window_pair = _HORIZON_I18N[horizon]
        if symbols:
            body = "".join(_sym(symbol) for symbol in symbols)
            if linked:
                body = f'<a class="rowlink" href="{href}">{body}</a>'
        else:
            body = _not_recorded("暂无", "None")
        cells.append(f"<span>{_t(zh_label, en_label)}</span><span>{body}</span>")
    return f'<div class="hz-mini">{"".join(cells)}</div>'


def index_inputs_verified(report: dict[str, Any]) -> bool:
    """Missing legacy/unknown freshness or input checks never prove a complete set of inputs."""
    return inputs_verified(report)


def index_threshold_unmet(report: dict[str, Any], horizon: str) -> bool:
    return threshold_unmet(report, horizon)


def render_index_horizons(report: dict[str, Any]) -> str:
    """Show final report conclusions without promoting candidates into recommendations."""
    summary = _horizon_summary(report)
    head = (
        f'<th scope="col">{_t("周期", "Horizon")}</th>'
        f'<th scope="col">{_t("最终结论", "Final conclusion")}</th>'
    )
    if summary is not None:
        head += f'<th scope="col" class="num">{_t("最高分 / 门槛", "Max score / gate")}</th>'
    rows = []
    for horizon, _label, _window in HORIZON_COLUMNS:
        (zh_label, en_label), (zh_window, en_window) = _HORIZON_I18N[horizon]
        symbols = displayed_horizon_symbols(report, horizon)
        if symbols:
            conclusion = "".join(_sym(symbol) for symbol in symbols)
        else:
            reason = (
                _t("候选未达到推荐门槛。", "Candidates did not meet the recommendation gate.")
                if index_threshold_unmet(report, horizon)
                else _t("原因见完整报告中的输入状态。", "See input status in the full report for the reason.")
            )
            conclusion = (
                f'<span class="none">{_t("本期无推荐", "No recommendation this period")}</span>'
                f'<span class="reason">{reason}</span>'
            )
        cells = (
            f'<th scope="row" data-h="周期"><span class="hz-name">{_t(zh_label, en_label)}</span>'
            f'<span class="hz-window">{_t(zh_window, en_window)}</span></th>'
            f'<td data-h="最终结论" data-h-en="Final conclusion">{conclusion}</td>'
        )
        if summary is not None:
            cells += (
                f'<td class="num" data-h="最高分 / 门槛" data-h-en="Max score / gate">'
                f"{_horizon_summary_cell(report, horizon, summary)}</td>"
            )
        rows.append(f"<tr>{cells}</tr>")
    note = ""
    if summary is not None:
        note = (
            '<div class="panel-body tips">'
            + _tip(
                "门槛说明",
                "Gate note",
                _t(
                    "最高分覆盖全部已评估候选；分数达到门槛本身不构成推荐，组件、新鲜度与市场确认门槛仍然适用。“未评估”表示本周期没有评估候选，不等于 0。",
                    "Max score covers all evaluated candidates. Meeting the score gate alone is not a recommendation; component, freshness and market-confirmation gates still apply. “Not evaluated” means no candidate was evaluated — it is not zero.",
                ),
            )
            + "</div>"
        )
    return (
        f'<table class="stack"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>{note}'
    )


def _empty_recommendation_reason_html(report: dict[str, Any]) -> str:
    return (
        '<p class="reason">'
        + _t(
            format_empty_recommendation_line(report),
            format_empty_recommendation_line(report, lang="en"),
        )
        + "</p>"
    )


def render_index_empty_conclusion(report: dict[str, Any]) -> str:
    # Emptiness is a property of the canonical final list, not of which horizon
    # cards happen to be displayable.  A report with picks but no optional
    # primary_horizon/horizon_actions data is still non-empty.
    if has_final_recommendations(report):
        return ""
    # An absent final_decisions field is not an empty recommendation result;
    # keep the legacy notice without inventing a scored-candidate explanation.
    reason = _empty_recommendation_reason_html(report) if final_decisions_recorded(report) else ""
    if _all_thresholds_checked(report):
        if all_scores_below_threshold(report):
            caveat = _t(
                "输入已核验完整；空结果本身就是结论：信号未达到门槛，而不是数据缺失。",
                "Inputs were verified complete. The empty result is itself the conclusion: signals did not meet the gate; this is not missing data.",
            )
        else:
            # Scores were at or above their gate, so the below-gate caveat
            # would contradict the reason line's "none entered" wording.
            caveat = _t(
                "输入已核验完整；空结果本身就是结论：信号未进入推荐，而不是数据缺失。",
                "Inputs were verified complete. The empty result is itself the conclusion: signals did not enter the recommendation list; this is not missing data.",
            )
        return (
            '<div class="notice n-info" role="note" style="margin:0 20px 16px">'
            f'<p><strong>{_t("本期三个周期均未产生合格推荐。", "No horizon produced a qualifying recommendation this period.")}</strong></p>'
            f'<p>{caveat}</p>'
            f"{reason}</div>"
        )
    if index_inputs_verified(report):
        return (
            '<div class="notice n-warn" role="note" style="margin:0 20px 16px">'
            f'<p><strong>{_t("本期三个周期均未产生合格推荐。", "No horizon produced a qualifying recommendation this period.")}</strong></p>'
            f'<p>{_t("输入已核验完整；部分周期缺少排名证据，尚不能判断信号是否达到门槛。请查看完整报告。", "Inputs were verified complete. Ranking evidence is missing for one or more horizons, so whether signals met the gate remains unknown. See the full report.")}</p>'
            f"{reason}</div>"
        )
    return (
        '<div class="notice n-warn" role="note" style="margin:0 20px 16px">'
        f'<p><strong>{_t("本期三个周期均未产生合格推荐，且输入不完整。", "No horizon produced a qualifying recommendation, and inputs are incomplete.")}</strong></p>'
        f'<p>{_t("部分输入缺失、过期或不可用；此空结果不能解读为“信号未达门槛”。请查看完整报告中的输入状态。", "Some inputs are missing, stale or unavailable, so this empty result cannot be read as “signals below the gate”. See input status in the full report.")}</p>'
        f"{reason}</div>"
    )


def _recent_table(reports: list[dict[str, Any]]) -> str:
    if not reports:
        return (
            '<div class="panel-body"><p class="muted small" style="margin:0">'
            + _t("暂无更多历史报告。", "No earlier reports.")
            + "</p></div>"
        )
    rows = []
    for report in reports:
        as_of = str(report.get("as_of", ""))
        filename = report_filename(report)
        decisions = report.get("final_decisions", {})
        count = len(decisions.get("recommendations", [])) if isinstance(decisions, dict) else 0
        count_en = "1 pick" if count == 1 else f"{count} picks"
        rows.append(
            f'<tr class="recent-report"><td data-h="日期" data-h-en="Date">'
            f'<a class="rowlink" href="{html.escape(filename, quote=True)}">'
            f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time></a></td>'
            f'<td data-h="频率" data-h-en="Cadence">{_cadence_html(report)}</td>'
            f'<td class="num" data-h="公开推荐" data-h-en="Public picks">{_t(f"{count} 项推荐", count_en)}</td></tr>'
        )
    return (
        '<table class="stack"><thead><tr>'
        f'<th scope="col">{_t("日期", "Date")}</th><th scope="col">{_t("频率", "Cadence")}</th>'
        f'<th scope="col" class="num">{_t("公开推荐", "Public picks")}</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def render_index_html(reports: list[dict[str, Any]], *, now: dt.datetime | None = None) -> str:
    sorted_reports = sorted(reports, key=lambda item: item["as_of"], reverse=True)
    reference_now = now or dt.datetime.now(dt.UTC)
    latest = next((item for item in sorted_reports if not is_report_expired(item, now=reference_now)), None)
    if latest is None and sorted_reports:
        latest = sorted_reports[0]
    banner = ""
    if latest is None:
        main = (
            '<section class="panel" aria-labelledby="latest-h">'
            f'<div class="panel-head"><h2 id="latest-h">{_t("暂无已发布报告", "No reports published yet")}</h2></div>'
            f'<div class="panel-body"><p class="muted" style="margin:0">{_t("研究报告发布后会显示在这里。当前没有可展示的结论、日期或输入状态。", "Research reports will appear here once published. There are no conclusions, dates or input statuses to show.")}</p></div>'
            "</section>"
        )
    else:
        latest_filename = report_filename(latest)
        expired = is_report_expired(latest, now=reference_now)
        expires_text = str(latest.get("expires_at") or "").strip()
        if expires_text:
            # The published state is visible without scripting; the client clock owns the flip.
            live, gone = ("", " hidden") if not expired else (" hidden", "")
            expires_day = expires_text[:10]
            status = (
                f'<span data-expires="{html.escape(expires_text, quote=True)}"></span>'
                + _status_badge("b-ok", "当前有效", "Current", f" data-when-current{live}")
                + _status_badge("b-warn", "已过期", "Expired", f" data-when-expired{gone}")
            )
            overline = (
                f'<span data-when-current{live}>{_t("最新一期", "Latest publication")}</span>'
                f'<span data-when-expired{gone}>{_t("最近一期 · 已过期", "Most recent · expired")}</span>'
            )
            banner = (
                f'<div class="notice n-warn" role="note" data-when-expired{gone}>'
                f'<p><strong>{_t("当前没有有效报告。", "No current report is available.")}</strong></p>'
                f'<p>{_t(f"以下为最近一期报告，已于 {expires_day} 过期，仅供历史查阅，不再作为当前公开结论。", f"The most recent report is shown below. It expired on {expires_day} and is kept for reference only; it is no longer a current public conclusion.")}</p></div>'
            )
        else:
            status = _status_badge("b-unk", "最新 · 有效期未记录", "Latest · expiry not recorded")
            overline = _t("最新一期", "Latest publication")
            banner = ""
        as_of = str(latest.get("as_of", ""))
        main = f"""
        <section class="panel" id="latest" aria-labelledby="latest-h">
          <div class="panel-head" style="border-bottom:0;padding-bottom:6px"><div>
            <p class="overline">{overline}</p>
            <h2 id="latest-h" style="font-size:22px">{_cadence_html(latest)} {_t("研究复盘", "research review")} · <time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time></h2>
          </div></div>
          {_facts_strip(latest, status_html=status)}
          {render_index_horizons(latest)}
          {render_index_empty_conclusion(latest)}
          <div class="panel-body" style="border-top:1px solid var(--rule)">{_check_summary(latest)}</div>
          <div class="actions"><a class="btn" href="{html.escape(latest_filename, quote=True)}">{_t("阅读完整报告", "Read full report")} →</a>
            <span class="small muted">{_t("含逐项理由、风险与输入证据", "Includes rationale, risks and input evidence")}</span></div>
        </section>
        """
    recent_reports = [item for item in sorted_reports if item is not latest][:INDEX_HISTORY_LIMIT]
    aside = f"""
      <aside class="panel recent" aria-labelledby="recent-h">
        <div class="panel-head"><h2 id="recent-h">{_t("近期报告", "Recent reports")}</h2></div>
        {_recent_table(recent_reports)}
        <div class="actions"><a class="btn btn-ghost" href="archive.html">{_t("查看全部归档", "View full archive")} →</a></div>
      </aside>
    """
    intro = (
        (render_issue_masthead(latest, reports=sorted_reports) if latest is not None else "")
        + f'<p class="overline">{_t("研究简报", "Research briefing")}</p>'
        f'<h1>{_t("智慧投顾研究", "Advisory Research")}</h1>'
        f'<p class="lead muted" style="margin-bottom:22px">{_t("将主题动量、市场确认与政策 / 新闻证据整理为按周期划分的研究结论。所有结论为非个性化研究输出。", "Theme momentum, market confirmation and policy/news evidence, organised into research conclusions by horizon. All conclusions are non-personalised research output.")}</p>'
    )
    body = intro + banner + f'<div class="home-grid">{main}{aside}</div>'
    return _page_chrome(
        title_zh="智慧投顾研究系统",
        title_en="Advisory Research",
        current="latest",
        body=body,
        provenance=_provenance_strip(latest) if latest is not None else "",
    )


def _published_picks(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Final public picks; the single source for every pick count and symbol list."""
    decisions = report.get("final_decisions")
    picks = decisions.get("recommendations", []) if isinstance(decisions, dict) else [
        item for item in report.get("recommendations", []) if item.get("rating") == "recommend"
    ]
    return [pick for pick in picks if isinstance(pick, dict)]


def render_archive_card(report: dict[str, Any]) -> str:
    as_of = str(report.get("as_of", ""))
    filename = report_filename(report)
    # Not summary.top_recommended_symbols: a stale summary must not advertise picks
    # that the report page itself does not publish.
    top_symbols = [
        str(pick.get("symbol")) for pick in _published_picks(report)[:5] if pick.get("symbol")
    ]
    symbols_html = "".join(_sym(symbol) for symbol in top_symbols) or _t(
        "本期无推荐", "No recommendation"
    )
    return (
        f'<tr class="archive-card"><td data-h="日期" data-h-en="Date">'
        f'<a class="mono" href="{html.escape(filename, quote=True)}">'
        f'<time datetime="{html.escape(as_of, quote=True)}">{html.escape(as_of)}</time></a></td>'
        f'<td data-h="频率" data-h-en="Cadence">{_cadence_html(report)}</td>'
        f'<td data-h="主要信号" data-h-en="Main signals">{_theme_cell(report)}</td>'
        f'<td data-h="推荐标的" data-h-en="Recommended symbols">{symbols_html}</td>'
        f'<td data-h="周期结论" data-h-en="By horizon">{render_horizon_snapshot(report, linked=True)}</td></tr>'
    )


def _archive_sidebar() -> str:
    return (
        '<aside class="panel archive-sidebar" aria-labelledby="archive-side-h">'
        f'<h2 id="archive-side-h">{_t("归档", "Archive")}</h2>'
        "<ul>"
        f'<li><a href="index.html">{_t("最新报告", "Latest report")}</a></li>'
        f'<li><a href="feed.xml">{_t("RSS 订阅", "RSS feed")}</a></li>'
        f'<li><a href="{html.escape(METHOD_DOC_URL, quote=True)}">{_t("方法说明", "Method")}</a></li>'
        "</ul></aside>"
    )


def render_archive_html(reports: list[dict[str, Any]]) -> str:
    sorted_reports = sorted(reports, key=lambda item: item["as_of"], reverse=True)
    intro = (
        f'<p class="overline">{_t("全部已发布报告", "All published reports")}</p>'
        f'<h1>{_t("历史归档", "Archive")}</h1>'
        f'<p class="lead muted" style="margin-bottom:6px">{_t("按月份列出全部已发布报告，最新在前。没有报告的月份不会显示。", "All published reports by month, newest first. Months without reports are not shown.")}</p>'
    )
    if not sorted_reports:
        body = intro + (
            '<div class="archive-layout"><div>'
            '<section class="panel section"><div class="panel-body">'
            f'<h2>{_t("暂无报告", "No reports yet")}</h2>'
            f'<p class="muted" style="margin:6px 0 0">{_t("报告发布后会按月份列在这里。", "Reports will be listed here by month once published.")}</p>'
            f"</div></section></div>{_archive_sidebar()}</div>"
        )
        return _page_chrome(
            title_zh="历史归档 - 智慧投顾研究系统",
            title_en="Archive - Advisory Research",
            current="archive",
            body=body,
        )
    groups: dict[str, list[dict[str, Any]]] = {}
    for report in sorted_reports:
        key = str(report.get("as_of", ""))[:7] or "unknown"
        groups.setdefault(key, []).append(report)

    sections = []
    for key, group_reports in groups.items():
        year, _, month = key.partition("-")
        month_number = int(month) if month.isdigit() else 0
        if 1 <= month_number <= 12:
            month_title = _t(
                f"{year} 年 {month_number} 月",
                f"{_MONTHS_EN[month_number - 1]} {year}",
            )
        else:
            month_title = html.escape(key)
        count = len(group_reports)
        count_en = "1 report" if count == 1 else f"{count} reports"
        rows = "".join(render_archive_card(report) for report in group_reports)
        anchor = html.escape(key, quote=True)
        sections.append(
            f'<section class="month" aria-labelledby="m-{anchor}">'
            f'<h2 id="m-{anchor}">{month_title} '
            f'<span class="count">{_t(f"{count} 份", count_en)}</span></h2>'
            '<div class="panel section" style="margin-top:10px"><table class="stack arch"><thead><tr>'
            f'<th scope="col">{_t("日期", "Date")}</th><th scope="col">{_t("频率", "Cadence")}</th>'
            f'<th scope="col">{_t("主要信号", "Main signals")}</th>'
            f'<th scope="col">{_t("推荐标的", "Recommended symbols")}</th>'
            f'<th scope="col">{_t("周期结论", "By horizon")}</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div></section>'
        )
    total = len(sorted_reports)
    body = (
        intro
        + f'<p class="small muted">{_t(f"共 {total} 份报告", f"{total} reports")}</p>'
        + f'<div class="archive-layout"><div>{"".join(sections)}</div>{_archive_sidebar()}</div>'
    )
    return _page_chrome(
        title_zh="历史归档 - 智慧投顾研究系统",
        title_en="Archive - Advisory Research",
        current="archive",
        body=body,
        provenance=_provenance_strip(sorted_reports[0]) if sorted_reports else "",
    )


def render_reports_index_json(reports: list[dict[str, Any]]) -> str:
    items = []
    for report in sorted(reports, key=lambda item: item["as_of"], reverse=True):
        as_of = str(report.get("as_of", ""))
        picks = _published_picks(report)
        horizon_counts = {
            horizon: sum(pick.get("primary_horizon") == horizon for pick in picks)
            for horizon in ("short", "medium", "long")
        }
        items.append(
            {
                "as_of": as_of,
                "cadence": str(report.get("cadence", "")),
                "html": report_filename(report),
                "json": f"advisory_report_{as_of}.json",
                "recommendation_count": len(picks),
                "horizon_counts": horizon_counts,
            }
        )
    return json.dumps({"schema_version": 1, "reports": items}, ensure_ascii=False, indent=2) + "\n"


def render_feed_xml(reports: list[dict[str, Any]], *, site_url: str, feed_title: str) -> str:
    channel = ET.Element("channel")
    ET.SubElement(channel, "title").text = feed_title
    ET.SubElement(channel, "link").text = site_url
    ET.SubElement(channel, "description").text = "QuantStrategyLab 智慧投顾研究系统，包含推荐理由、周期和风险提示。"
    for report in sorted(reports, key=lambda item: item["as_of"], reverse=True)[:RSS_ITEM_LIMIT]:
        filename = report_filename(report)
        link = f"{site_url.rstrip('/')}/{quote(filename)}"
        item = ET.SubElement(channel, "item")
        research = has_research_sections(report)
        cadence_en = CADENCE_LABELS_EN.get(str(report.get("cadence", "")), "")
        ET.SubElement(item, "title").text = (
            f"{report['as_of']} {cadence_en} research screens"
            if research
            else f"{report['as_of']} {cadence_label(report)}智慧投顾研究"
        )
        ET.SubElement(item, "link").text = link
        ET.SubElement(item, "guid").text = link
        ET.SubElement(item, "pubDate").text = format_datetime(report["generated_at"])
        if research:
            sections = report["research_sections"]
            watch = ", ".join(sections["etf_section"]["watchlist"]) or "none"
            ET.SubElement(item, "description").text = (
                f"Sector ETF screen watchlist: {watch}. Data as of {sections.get('data_as_of') or 'unknown'}. "
                f"{DISCLAIMER}."
            )
            continue
        top_symbols = ", ".join(report["summary"].get("top_recommended_symbols", []))
        top_themes = format_theme_ids(report["summary"].get("top_theme_ids", []))
        ET.SubElement(item, "description").text = (
            f"主要信号={top_themes or '无'}；系统结论={top_symbols or '无'}。"
            "智慧投顾研究输出；不包含下单、仓位配置或账户级建议。"
        )
    rss = ET.Element("rss", {"version": "2.0"})
    rss.append(channel)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")
