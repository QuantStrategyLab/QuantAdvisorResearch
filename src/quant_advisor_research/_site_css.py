"""Stylesheets of the published site: two inks on plain paper, like a markets page.

Red carries one meaning only: a negative figure, a missing input or a disagreement.
"""

from __future__ import annotations

_DARK_TOKENS = """
      color-scheme: dark;
      --canvas: #131313; --surface: #131313; --surface-2: #1f1f1f;
      --ink: #ededeb; --ink-2: #b4b4b0; --ink-3: #a3a39f;
      --rule: #363636; --rule-strong: #6a6a67; --bar: #dadad7;
      --red: #ff7a74; --accent: #ededeb; --accent-ink: #131313; --focus: #ff7a74;
      --ok: #8fcf9f; --warn: #e6b65c; --bad: #ff7a74; --unk: #a3a39f; --info: #ededeb;
      --meter-track: #363636; --meter-fill: #dadad7; --meter-threshold: #ff7a74;"""

SITE_BASE_CSS = """
    @font-face { font-family: "Libre Franklin"; src: url("libre-franklin.woff2") format("woff2");
      font-weight: 100 900; font-display: swap; }
    @font-face { font-family: "Source Serif 4"; src: url("source-serif-4.woff2") format("woff2");
      font-weight: 200 900; font-display: swap; }
    :root {
      color-scheme: light;
      --canvas: #ffffff;
      --surface: #ffffff;
      --surface-2: #f3f3f1;
      --ink: #111111;
      --ink-2: #4c4c4a;
      --ink-3: #5c5c5a;
      --rule: #d4d4d2;
      --rule-strong: #8a8a87;
      --bar: #111111;
      --red: #c2141f;
      --accent: #111111;
      --accent-ink: #ffffff;
      --focus: #c2141f;
      --ok: #1d6b35;
      --warn: #855200;
      --bad: #c2141f;
      --unk: #5c5c5a;
      --info: #111111;
      --meter-track: #d4d4d2;
      --meter-fill: #111111;
      --meter-threshold: #c2141f;
      --serif: "Source Serif 4", Georgia, "Times New Roman", serif;
      --sans: "Libre Franklin", "Franklin Gothic Book", "Helvetica Neue", Arial, sans-serif;
      --mono: ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
      --measure: 68ch;
      --fw-heading: 780;
      --fw-label: 700;
    }
    html[data-theme="dark"] {""" + _DARK_TOKENS + """
    }
    @media (prefers-color-scheme: dark) {
      html[data-theme="auto"] {""" + _DARK_TOKENS + """
      }
    }
    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    html { -webkit-text-size-adjust: 100%; }
    body { margin: 0; background: var(--canvas); color: var(--ink); font: 16px/1.5 var(--sans); }
    a { color: inherit; text-underline-offset: .18em; text-decoration-thickness: 1px; }
    a:hover { text-decoration-thickness: 2px; }
    :focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
    #content:focus { outline: none; }
    .skip-link { position: absolute; left: 12px; top: -60px; background: var(--ink); color: var(--canvas);
      padding: 10px 14px; z-index: 40; }
    .skip-link:focus { top: 8px; }
    .num, time, .mono { font-variant-numeric: tabular-nums lining-nums; }
    .neg { color: var(--red); }
    .wrap { width: min(1240px, 100% - 48px); margin-inline: auto; }

    /* Nameplate and navigation. */
    .nameplate { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; padding: 26px 0 14px; }
    .brand { font-weight: 880; font-size: 34px; line-height: 1; letter-spacing: -.035em; text-decoration: none; }
    .issue { text-align: right; font-size: 15px; color: var(--ink-2); }
    .issue p { margin: 0; }
    .issue-line { color: var(--ink); font-weight: var(--fw-label); font-variant-numeric: tabular-nums; }
    .primary-nav { display: flex; align-items: center; gap: 24px; border-top: 4px solid var(--ink);
      border-bottom: 1px solid var(--ink); font-size: 15px; }
    .primary-nav ul { list-style: none; display: flex; gap: 26px; margin: 0; padding: 0; }
    .primary-nav a { display: inline-flex; align-items: center; min-height: 44px; text-decoration: none; }
    .primary-nav a:hover { text-decoration: underline; }
    .primary-nav a[aria-current="page"] { font-weight: var(--fw-label); }
    .research-only { margin: 0 0 0 auto; color: var(--ink-2); }
    .theme-toggle { width: 44px; height: 44px; margin-right: -12px; padding: 12px; border: 0; background: none;
      color: inherit; cursor: pointer; }
    .theme-toggle svg { display: block; width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.5; }
    .theme-toggle .half { fill: currentColor; stroke: none; }
    html[data-theme="light"] .theme-toggle .half { display: none; }
    html[data-theme="dark"] .theme-toggle .disc { fill: currentColor; }

    /* Freshness of legacy inputs; colour only for stale or failed. */
    .provenance { border-bottom: 1px solid var(--rule); font-size: 14px; color: var(--ink-2); }
    .provenance .wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 18px; padding: 9px 0; }
    .prov-window { font-weight: var(--fw-label); color: var(--ink); }
    .prov-list { list-style: none; display: flex; flex-wrap: wrap; gap: 4px 18px; margin: 0; padding: 0; }
    .prov-item { display: inline-flex; align-items: center; gap: 6px; }
    .prov-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ink-3); flex: none; }
    .prov-item[data-state="stale"] { color: var(--warn); }
    .prov-item[data-state="stale"] .prov-dot { background: var(--warn); }
    .prov-item[data-state="failed"] { color: var(--bad); }
    .prov-item[data-state="failed"] .prov-dot { background: var(--bad); border-radius: 0; }
    .prov-item[data-state="unknown"] .prov-dot { background: transparent; border: 1px solid var(--ink-3); }

    main { padding: 40px 0 56px; }
    h1, h2, h3 { margin: 0; text-wrap: balance; }
    h1 { font: var(--fw-heading) clamp(32px, 4.4vw, 56px)/1.04 var(--sans); letter-spacing: -.04em; margin-bottom: 14px; }
    h2 { font: var(--fw-heading) 26px/1.15 var(--sans); letter-spacing: -.025em; }
    h3 { font: var(--fw-heading) 17px/1.35 var(--sans); letter-spacing: -.01em; }
    strong, b { font-weight: var(--fw-label); }
    .overline { font-size: 15px; color: var(--ink-2); margin: 0 0 6px; }
    .panel { border-top: 4px solid var(--ink); }
    .panel-head { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 4px 16px; padding: 12px 0 10px; }
    .aside { color: var(--ink-2); font-size: 14px; }
    .panel-body { padding: 10px 0 14px; }
    .section { margin-top: 48px; }
    .muted { color: var(--ink-2); }
    .small { font-size: 14px; }
    .lead { font: 400 19px/1.5 var(--serif); max-width: var(--measure); margin: 0; text-wrap: pretty; }

    .facts { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 0 20px; margin: 14px 0 0; border-top: 1px solid var(--rule); }
    .facts div { padding: 10px 0; }
    .facts dt { font-size: 14px; color: var(--ink-2); }
    .facts dd { margin: 2px 0 0; font-size: 15px; }

    /* Status is always a glyph and a word, never colour alone. */
    .badge { display: inline-flex; align-items: center; gap: 6px; font-size: 15px; font-weight: var(--fw-label); white-space: nowrap; }
    .facts .badge { white-space: normal; line-height: 1.3; min-height: 24px; }
    .badge::before { content: ""; width: 7px; height: 7px; display: inline-block; flex: none; }
    .b-ok { color: var(--ok); } .b-ok::before { background: currentColor; border-radius: 50%; }
    .b-warn { color: var(--warn); } .b-warn::before { border: 1.5px solid currentColor; transform: rotate(45deg); }
    .b-bad { color: var(--bad); } .b-bad::before { background: currentColor; height: 2px; }
    .b-unk { color: var(--unk); } .b-unk::before { border: 1.5px dashed currentColor; border-radius: 50%; }
    .b-info { color: var(--info); } .b-info::before { border: 1.5px solid currentColor; border-radius: 50%; }

    .notice { border: 1px solid var(--rule-strong); padding: 14px 18px; margin: 0 0 28px; max-width: 80ch; }
    .notice p { margin: 0; } .notice p + p { margin-top: 4px; }
    .n-warn, .n-bad { border-color: var(--red); }
    .n-warn > p:first-child strong, .n-bad > p:first-child strong { color: var(--red); }

    table { width: 100%; border-collapse: collapse; }
    th, td { text-align: left; vertical-align: top; padding: 11px 18px 11px 0; border-top: 1px solid var(--rule); }
    th:last-child, td:last-child { padding-right: 0; }
    thead th { font-size: 14px; font-weight: 400; color: var(--ink-2); border-top: 0; padding-block: 4px 8px; }
    tbody th { font-weight: 400; }
    td.num, th.num { text-align: right; white-space: nowrap; }
    .hz-name { font-weight: var(--fw-label); }
    .hz-window { color: var(--ink-2); font-size: 14px; font-weight: 400; display: block; }
    .sym { font-weight: var(--fw-label); display: inline-block; margin-right: 12px; }
    .none { color: var(--ink-2); }
    .reason { display: block; color: var(--ink-2); font-size: 14px; margin-top: 2px; }
    .gate { color: var(--ink-2); }

    footer { border-top: 1px solid var(--ink); font-size: 14px; color: var(--ink-2); }
    footer .wrap { padding: 20px 0 44px; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 24px 64px; }
    footer p { margin: 0 0 8px; max-width: 90ch; }
    footer strong { color: var(--ink); }
    footer ul { list-style: none; margin: 0; padding: 0; }
    footer li { margin-bottom: 6px; }

    .tip { position: relative; display: inline-flex; align-items: center; cursor: help; color: var(--ink-2);
      text-decoration: underline dotted; text-underline-offset: 3px; }
    .tip-body { display: none; position: absolute; z-index: 30; left: 0; top: calc(100% + 6px); width: max-content;
      max-width: min(340px, calc(100vw - 32px)); padding: 10px 12px; background: var(--surface); color: var(--ink);
      border: 1px solid var(--ink); font: 400 14px/1.5 var(--sans); text-align: left; white-space: normal; }
    .tip:hover .tip-body, .tip:focus .tip-body, .tip:focus-within .tip-body, .tip[data-open] .tip-body { display: block; }
    .tips { display: flex; flex-wrap: wrap; gap: 10px 22px; align-items: center; font-size: 14px; }
    .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

    details.evidence > summary { list-style: none; cursor: pointer; display: flex; align-items: baseline; gap: 16px; padding: 12px 0 10px; }
    details.evidence > summary::-webkit-details-marker { display: none; }
    details.evidence > summary::after { content: "+"; margin-left: auto; font-size: 22px; line-height: 1; }
    details.evidence[open] > summary::after { content: "−"; }
    details.evidence .panel-title { font: var(--fw-heading) 26px/1.15 var(--sans); letter-spacing: -.025em; }
    details.evidence tr.row-stale, details.evidence tr.row-excluded, details.evidence tr.row-unknown { color: var(--ink-2); }

    .side { display: grid; gap: 32px; }
    .archive-sidebar { padding-top: 12px; }
    .archive-sidebar h2, .toc h2 { font-size: 17px; margin-bottom: 6px; }
    .archive-sidebar ul { list-style: none; margin: 0; padding: 0; }
    .archive-sidebar li { padding: 4px 0; }
    .archive-layout { display: grid; grid-template-columns: minmax(0, 1fr) 220px; gap: 56px; align-items: start; }
"""

REPORT_PAGE_CSS = """
    .crumbs { font-size: 14px; color: var(--ink-2); margin: 0 0 22px; }
    .toc { position: sticky; top: 16px; font-size: 15px; }
    .toc .panel-head { padding-bottom: 0; }
    .toc ol { margin: 0; padding: 0; list-style: none; }
    .toc li { padding: 4px 0; }
    .report-grid { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 56px; align-items: start; }
    .cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 32px; }
    .col, .hz-card { border: 0; border-top: 1px solid var(--rule); min-width: 0; }
    .col-head { padding: 12px 0 8px; }
    .scoreline { margin-top: 4px; font-size: 14px; color: var(--ink-2); }
    .hz-conclusion { margin: 6px 0 0; }
    .hz-themes { display: flex; flex-wrap: wrap; gap: 2px 14px; margin-top: 10px; font-size: 14px; color: var(--ink-2); }
    .meter { margin-top: 12px; }
    .meter-head { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; color: var(--ink-2); }
    .meter-track { position: relative; display: block; height: 8px; margin-top: 5px; background: var(--meter-track); }
    .meter-fill { display: block; height: 100%; width: var(--meter-value, 0%); background: var(--meter-fill); }
    .meter-threshold { position: absolute; left: var(--meter-threshold, 100%); top: -4px; bottom: -4px; width: 2px;
      background: var(--red); }
    .sparkline { margin: 12px 0 0; min-width: 0; }
    .sparkline-svg { display: block; width: 100%; height: 40px; overflow: visible; }
    .sparkline-ends { display: flex; justify-content: space-between; gap: 8px; margin-top: 4px; font-size: 13px; color: var(--ink-2); }
    .hz-empty strong, .hz-empty-note { display: block; }
    .hz-empty-note { color: var(--ink-2); font-size: 14px; }
    .pick { padding: 14px 0; border-top: 1px solid var(--rule); }
    .pick-head { display: flex; align-items: baseline; gap: 10px; }
    .rank { font-size: 14px; color: var(--ink-2); }
    .pick-name { color: var(--ink-2); font-size: 15px; margin: 2px 0 8px; }
    .pick dl { margin: 0; }
    .pick dt { font-size: 14px; color: var(--ink-2); margin-top: 10px; }
    .pick dd { margin: 2px 0 0; font: 400 16px/1.45 var(--serif); }
    .empty-col { padding: 8px 0; margin: 0; }
    .status-cell { white-space: nowrap; }
    code, .code { font-family: var(--mono); font-size: 13px; color: var(--ink-2); word-break: break-word; }
    .src-url { word-break: break-all; }
    .legend { padding: 12px 0; max-width: 90ch; }
"""

INDEX_PAGE_CSS = """
    .home-grid { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 64px; align-items: start; margin-top: 32px; }
    .actions { display: flex; gap: 14px; align-items: center; padding: 14px 0; border-top: 1px solid var(--rule); flex-wrap: wrap; }
    .btn { display: inline-flex; align-items: center; min-height: 44px; font-weight: var(--fw-label); }
    .check-summary { display: flex; gap: 6px 18px; flex-wrap: wrap; margin-top: 4px; }
"""

ARCHIVE_PAGE_CSS = """
    .month { margin-top: 40px; }
    .month h2 { display: flex; align-items: baseline; gap: 12px; }
    .month h2 .count { font-size: 14px; font-weight: 400; letter-spacing: 0; color: var(--ink-2); }
    .month .panel { border-top-width: 1px; margin-top: 10px; padding-top: 6px; }
    .arch { font-size: 15px; table-layout: fixed; }
    .arch th:nth-child(1) { width: 14%; } .arch th:nth-child(2) { width: 10%; } .arch th:nth-child(4) { width: 22%; }
    .arch th:nth-child(5) { width: 26%; }
    .hz-mini { display: grid; grid-template-columns: auto 1fr; gap: 0 12px; }
    .hz-mini > span:nth-child(odd) { color: var(--ink-2); }
"""

# The weekly desk: lead, sector comparison, stock table, data notes.
DESK_CSS = """
    .desk-lead { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 64px; padding-bottom: 52px; }
    .desk-lead h1 { font-size: clamp(34px, 4.6vw, 62px); line-height: 1.02; margin: 0; }
    .standfirst { font: 400 21px/1.45 var(--serif); margin: 20px 0 0; max-width: 64ch; text-wrap: pretty; }
    .standfirst p { margin: 0 0 .55em; }
    .narrow { display: none; }
    .verdicts { align-self: start; border-top: 1px solid var(--ink); font-size: 15px; }
    .verdicts h2 { font-size: 16px; letter-spacing: -.01em; padding: 10px 0 8px; }
    .verdicts dl { margin: 0; }
    .verdicts dl div { display: grid; grid-template-columns: 116px minmax(0, 1fr); gap: 12px; border-top: 1px solid var(--rule); padding: 9px 0; }
    .verdicts dt, .verdicts dd { margin: 0; line-height: 1.35; }
    .verdicts small { display: block; font-size: 13px; font-weight: 400; color: var(--ink-2); }
    .verdicts .sym { margin-right: 8px; }
    .verdicts p { margin: 0; border-top: 1px solid var(--rule); padding-top: 10px; font-size: 14px; color: var(--ink-2); }
    .desk { border-top: 4px solid var(--ink); padding: 14px 0 60px; }
    .desk-head { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 560px); gap: 12px 64px; margin-bottom: 26px; }
    .desk-head h2, .desk-notes h2 { font-size: 28px; }
    .desk-head p { margin: 3px 0 0; font: 400 18px/1.45 var(--serif); }

    .ranks { --k: .8; display: grid; grid-template-columns: 290px minmax(0, 1fr) 190px 280px; }
    .ranks-key { font-size: 14px; color: var(--ink-2); padding-bottom: 8px; }
    .rk { height: 38px; display: flex; align-items: center; gap: 12px; border-top: 1px solid var(--rule); white-space: nowrap;
      font-variant-numeric: tabular-nums lining-nums; }
    .rk b { width: 46px; flex: none; } .rk i { font-style: normal; color: var(--ink-2); width: 22px; flex: none; text-align: right; }
    .rk .short, .ranks .second { display: none; }
    .rk.hot b, .rk.hot span { color: var(--red); }
    .rk.bar { position: relative; }
    .rk.bar u { position: absolute; top: 10px; height: 18px; left: calc(var(--x) * var(--k) * 1%); width: calc(var(--w) * var(--k) * 1%);
      background: var(--bar); }
    .rk.bar u.down { background: var(--red); }
    .rk.bar em { position: absolute; font-style: normal; font-size: 15px; left: calc(var(--e) * var(--k) * 1% + 8px); }
    .ranks svg { display: block; width: 100%; height: 100%; }
    .ranks path { fill: none; stroke: var(--rule); stroke-width: 1.5; vector-effect: non-scaling-stroke; }
    .ranks path.hot { stroke: var(--red); stroke-width: 2.5; }
    .desk-note { font-size: 14px; color: var(--ink-2); margin: 14px 0 0; }

    .stocks { font-variant-numeric: tabular-nums lining-nums; }
    .stocks th, .stocks td { text-align: right; vertical-align: middle; white-space: nowrap; padding: 0 0 0 18px; height: 44px; }
    .stocks thead th { height: auto; vertical-align: bottom; line-height: 1.25; padding-bottom: 8px; }
    .stocks .l { text-align: left; padding-left: 0; }
    .stocks .watch { text-align: left; white-space: normal; font-size: 14px; line-height: 1.25; color: var(--ink-2); padding-left: 32px; }
    .stocks .hz th { height: auto; text-align: left; padding: 18px 0 6px; border-top: 1px solid var(--ink); font-weight: var(--fw-label); }
    .stocks .hz span { font-weight: 400; color: var(--ink-2); }
    .stocks button { all: unset; box-sizing: border-box; cursor: pointer; display: inline-flex; align-items: center; gap: 10px;
      min-height: 44px; width: 100%; font-weight: var(--fw-label); }
    .stocks button:focus-visible { outline: 3px solid var(--focus); }
    .stocks button span { font-weight: 400; }
    .stocks button[aria-expanded]::before { content: ""; width: 7px; height: 7px; border: solid; border-width: 0 2px 2px 0; transform: rotate(-45deg); }
    .stocks button[aria-expanded="true"]::before { transform: rotate(45deg); }
    .stocks tr.stock:hover > * { background: var(--surface-2); }
    .stocks tr.case td { border: 0; height: auto; padding: 4px 0 26px 24px; text-align: left; white-space: normal; }
    .case-grid { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px 56px; }
    .case-grid h3 { font-size: 14px; letter-spacing: 0; margin-bottom: 4px; }
    .case-grid ul { list-style: none; margin: 0; padding: 0; font: 400 17px/1.4 var(--serif); }
    .case-grid li { padding: 5px 0; }
    .case-numbers { grid-column: 1 / -1; font-size: 14px; color: var(--ink-2); }
    .case-numbers p { margin: 0 0 4px; }
    .desk summary { cursor: pointer; padding: 10px 0; color: var(--ink-2); }
    .stocks tr.watch-line td { height: auto; border: 0; padding: 0 0 12px 17px; text-align: left; white-space: normal;
      font-size: 14px; line-height: 1.35; color: var(--ink-2); }

    .desk-notes { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 560px); gap: 40px 64px; }
    .rows { list-style: none; margin: 12px 0 0; padding: 0; }
    .rows li { display: flex; justify-content: space-between; gap: 20px; border-top: 1px solid var(--rule); padding: 10px 0; }
    .rows li > span:last-child { color: var(--ink-2); text-align: right; }
    .rows li > span.neg { color: var(--red); }
    .plain { margin: 12px 0; padding: 0 0 0 18px; max-width: 90ch; }
    .plain li { padding: 3px 0; overflow-wrap: anywhere; }
"""

# Emitted after the page CSS: at equal specificity these overrides would otherwise lose.
SITE_MEDIA_CSS = """
    @media (max-width: 960px) {
      .home-grid, .report-grid { grid-template-columns: minmax(0, 1fr); }
      .home-grid, .report-grid, .archive-layout { gap: 36px; }
      .archive-layout { grid-template-columns: minmax(0, 1fr); }
      .report-grid > .side { order: 2; }
      .toc { position: static; }
      .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .desk-lead, .desk-head, .desk-notes { grid-template-columns: minmax(0, 1fr); }
      .desk-lead { gap: 32px; padding-bottom: 40px; }
      .stocks .wide { display: none; }
      tr.narrow { display: table-row; } span.narrow { display: inline; }
      .ranks { --k: .52; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr) 82px; }
      .ranks .lines, .ranks .other { display: none; }
      .ranks .second { display: block; text-align: right; }
      .second .rk { justify-content: flex-end; } .second .rk i { color: var(--ink); width: auto; }
      .steep { display: none; }
    }
    @media (max-width: 640px) {
      .wrap { width: calc(100% - 32px); }
      main { padding-top: 26px; }
      .nameplate { display: block; padding: 18px 0 12px; }
      .brand { font-size: 28px; }
      .issue { text-align: left; margin-top: 8px; font-size: 14px; }
      .primary-nav ul { gap: 20px; }
      .primary-nav { flex-wrap: wrap; gap: 0 20px; }
      .theme-toggle { margin-left: auto; }
      .research-only { order: 3; flex-basis: 100%; margin: 0; padding: 6px 0 8px; border-top: 1px solid var(--rule); font-size: 14px; }
      .cols { grid-template-columns: minmax(0, 1fr); }
      .toc { display: none; }
      .standfirst { font-size: 18px; margin-top: 14px; }
      .rk { height: 42px; font-size: 14px; gap: 7px; } .rk.bar u { top: 12px; }
      .first .rk i { display: none; } .rk b { width: 38px; }
      .rk .short { display: inline; } .rk .short + .full { display: none; }
      .stocks { font-size: 15px; } .stocks th, .stocks td { padding-left: 8px; }
      .stocks .l, .stocks .hz th { padding-left: 0; }
      .stocks button span { display: none; }
      .stocks tr.case td { padding-left: 0; }
      .stocks tr.watch-line td { padding-left: 17px; }
      .case-grid { grid-template-columns: minmax(0, 1fr); }
      /* Tables become stacked label/value rows; no horizontal scrolling. */
      table.stack thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
      table.stack, table.stack tbody, table.stack tr, table.stack td, table.stack th { display: block; width: 100%; }
      table.stack tr { border-top: 1px solid var(--rule); padding: 8px 0; }
      table.stack td, table.stack th { border: 0; padding: 3px 0; text-align: left; }
      table.stack td[data-h]::before { content: attr(data-h); display: block; font-size: 13px; color: var(--ink-2); }
      footer .wrap { grid-template-columns: minmax(0, 1fr); }
    }
    @media print {
      .theme-toggle, .primary-nav ul, .skip-link, .toc { display: none; }
      .stocks tr.case[hidden] { display: table-row !important; }
    }
    @media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
"""
