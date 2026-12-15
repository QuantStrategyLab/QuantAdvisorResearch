from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from .advisory_report import (
    AISignalValidationError,
    build_advisory_report,
    load_trusted_ai_signal,
    render_markdown,
    write_json,
    write_text,
)
from .artifacts import write_report_manifest
from .market_confirmation import (
    EXCLUDED_SYMBOLS,
    PriceBar,
    build_market_confirmation_rows,
    collect_symbols,
    load_proxy_urls,
    load_theme_momentum,
    write_market_confirmation_csv,
)
from .monthly_review import build_monthly_review, render_monthly_review_markdown
from .publisher import (
    preflight_publish_destinations,
    publish_reports,
    report_filename,
    require_publish_candidates,
    unique_report_paths_by_content,
)
from .recommendation_review import build_recommendation_review, render_recommendation_review_markdown
from .r1000_snapshot import load_snapshot
from .research_sections import (
    MIN_ETF_SYMBOLS_WITH_DATA,
    MIN_STOCK_SYMBOLS_WITH_DATA,
    InsufficientMarketDataError,
    load_bars_with_provenance,
    require_enough_data,
)
from .stock_events import EventLedger, collect_events
from .stock_llm import settings_from_env
from .stock_section import build_stock_section, choose_pool
from .sector_momentum import (
    US_SECTOR_ETF_TICKERS,
    build_top3_candidates_export,
    evaluate_sector_momentum,
)


DEFAULT_SITE_URL = "https://quantstrategylab.github.io/QuantAdvisorResearch"
DEFAULT_FEED_TITLE = "Quant Advisor Research"
REPORT_JSON_PATTERN = re.compile(r"advisory_report_\d{4}-\d{2}-\d{2}\.json")


@dataclass(frozen=True)
class BuildPipelineResult:
    as_of: dt.date
    output_dir: Path
    report_json: Path
    report_md: Path
    report_manifest: Path
    market_confirmation: Path | None
    monthly_review_json: Path | None = None
    monthly_review_md: Path | None = None
    recommendation_review_json: Path | None = None
    recommendation_review_md: Path | None = None
    top3_candidates_json: Path | None = None
    top3_candidates_latest_json: Path | None = None
    site_output_dir: Path | None = None
    recovered_report_count: int = 0


def parse_date(value: str) -> dt.date:
    return dt.date.fromisoformat(value.strip())


def default_daily_as_of(today: dt.date | None = None) -> dt.date:
    current = today or dt.datetime.now(dt.UTC).date()
    return current - dt.timedelta(days=1)


def default_weekly_as_of(today: dt.date | None = None) -> dt.date:
    current = today or dt.datetime.now(dt.UTC).date()
    days_since_saturday = (current.weekday() - 5) % 7 or 7
    return current - dt.timedelta(days=days_since_saturday)


def default_monthly_as_of(today: dt.date | None = None) -> dt.date:
    current = today or dt.datetime.now(dt.UTC).date()
    return current.replace(day=1) - dt.timedelta(days=1)


def existing_optional_path(value: str | Path | None) -> Path | None:
    if value in {None, ""}:
        return None
    path = Path(str(value))
    return path if path.exists() else None


def required_path(value: str | Path, *, label: str) -> Path:
    path = Path(str(value))
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")
    return path


def write_github_output(values: dict[str, str]) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        return
    with Path(output_path).open("a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def copy_if_different(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and source.resolve() == destination.resolve():
        return
    shutil.copyfile(source, destination)


def build_market_confirmation_artifact(
    *,
    as_of: dt.date,
    political_watchlist_path: str | Path | None,
    ai_signal_path: str | Path | None,
    theme_momentum_path: str | Path | None,
    output_path: Path,
    benchmark: str,
    max_symbols: int,
    request_pause_seconds: float,
    proxy_list: str | Path | None,
    proxy_urls_text: str,
    proxy_pool_url: str,
    use_network: bool,
    cache_dir: str | Path | None,
    cache_max_age_days: int,
) -> Path:
    theme_momentum = load_theme_momentum(theme_momentum_path) if theme_momentum_path else None
    ai_signal = None
    if ai_signal_path:
        try:
            ai_signal = load_trusted_ai_signal(ai_signal_path)
        except AISignalValidationError:
            pass
    symbols = set(
        collect_symbols(
            political_watchlist_path=political_watchlist_path,
            ai_signal_path=None,
            theme_momentum=theme_momentum,
            max_symbols=2**31 - 1,
        )
    )
    if ai_signal:
        for symbol in ai_signal.get("universe", []):
            if isinstance(symbol, str) and symbol.strip():
                symbols.add(symbol.upper())
        for key in ("candidate_bias", "research_bias", "symbol_bias", "symbol_theme_exposure"):
            value = ai_signal.get(key)
            if isinstance(value, dict):
                symbols.update(str(symbol).upper() for symbol in value if str(symbol).strip())
    symbols = sorted(symbols - EXCLUDED_SYMBOLS)[:max_symbols]
    proxy_urls = load_proxy_urls(
        proxy_list_path=proxy_list,
        proxy_urls_text=proxy_urls_text,
        proxy_pool_url=proxy_pool_url,
    )
    if proxy_urls:
        print(f"market_data_notice: proxy_pool_loaded count={len(proxy_urls)}")
    rows = build_market_confirmation_rows(
        symbols=symbols,
        as_of=as_of,
        benchmark=benchmark,
        theme_momentum=theme_momentum,
        use_network=use_network,
        request_pause_seconds=request_pause_seconds,
        proxy_urls=proxy_urls,
        cache_dir=cache_dir,
        cache_max_age_days=cache_max_age_days,
    )
    write_market_confirmation_csv(output_path, rows)
    print(f"market_confirmation_rows={len(rows)} symbols_requested={len(symbols)} output={output_path}")
    return output_path


def recover_published_reports(
    *,
    site_url: str,
    history_dir: Path,
    current_as_of: dt.date,
    timeout: int = 20,
) -> list[Path]:
    history_dir.mkdir(parents=True, exist_ok=True)
    index_url = f"{site_url.rstrip('/')}/reports_index.json"
    try:
        with urlopen(index_url, timeout=timeout) as response:  # noqa: S310 - public GitHub Pages archive URL.
            index = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - best-effort archive recovery.
        print(f"archive_recovery_notice: unavailable reason={type(exc).__name__}")
        return []

    paths: list[Path] = []
    seen_as_of = {current_as_of.isoformat()}
    for item in index.get("reports", []):
        if not isinstance(item, dict):
            continue
        as_of = str(item.get("as_of", "")).strip()
        json_name = Path(str(item.get("json", ""))).name
        if not as_of or as_of in seen_as_of or not REPORT_JSON_PATTERN.fullmatch(json_name):
            continue
        seen_as_of.add(as_of)
        url = f"{site_url.rstrip('/')}/{quote(json_name)}"
        destination = history_dir / json_name
        try:
            with urlopen(url, timeout=timeout) as response:  # noqa: S310 - public GitHub Pages report JSON URL.
                destination.write_bytes(response.read())
            payload = json.loads(destination.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - best-effort archive recovery.
            print(f"archive_recovery_notice: skipped={json_name} reason={type(exc).__name__}")
            continue
        if str(payload.get("as_of", "")) != as_of:
            print(f"archive_recovery_notice: skipped={json_name} reason=as_of_mismatch")
            continue
        paths.append(destination)
    print(f"archive_recovery_count={len(paths)}")
    return paths


def load_sector_momentum_artifact(
    *,
    as_of: dt.date,
    benchmark: str = "SPY",
    proxy_urls: list[str] | None = None,
    use_network: bool = False,
    cache_dir: str | Path | None = None,
    cache_max_age_days: int = 14,
) -> dict[str, object]:
    """Load/fetch US sector ETF + SPY daily bars and evaluate TSMOM + shadow Residual Momentum."""

    normalized_benchmark = benchmark.strip().upper()
    if normalized_benchmark != "SPY":
        raise ValueError(f"sector_momentum requires benchmark='SPY', got {benchmark!r}")

    sector_momentum, _stock, _provenance = load_research_inputs(
        as_of=as_of,
        proxy_urls=proxy_urls,
        use_network=use_network,
        cache_dir=cache_dir,
        cache_max_age_days=cache_max_age_days,
        include_stocks=False,
        enforce_minimum=False,
    )
    return sector_momentum


def _build_stocks(
    load, spy_bars: list[PriceBar], *, as_of: dt.date, use_network: bool, cache_dir: str | Path | None
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Pool, prices, events and scoring for the stock section (reading-only)."""

    snapshot_rows, snapshot_reason = load_snapshot(os.environ.get("QAR_R1000_SNAPSHOT"), as_of=as_of)
    pool, pool_source = choose_pool(snapshot_rows)
    bars: dict[str, list[PriceBar]] = {}
    records: list[dict[str, object]] = []
    for spec in pool:
        bars[spec.ticker], record = load(spec.ticker)
        records.append(record)
    now = dt.datetime.now(dt.UTC)
    ledger_path = Path(cache_dir) / "stock-events-ledger.json" if cache_dir else None
    ledger = EventLedger(ledger_path, now=now)
    statuses = collect_events(as_of=as_of, pool=pool, ledger=ledger) if use_network else []
    ledger.save()
    section = build_stock_section(
        as_of=as_of, generated_at=now.replace(microsecond=0).isoformat().replace("+00:00", "Z"), pool=pool,
        pool_source=pool_source, bars=bars, spy_bars=spy_bars, events=ledger.recent(as_of), feed_statuses=statuses,
        snapshot_rows=snapshot_rows, snapshot_reason=snapshot_reason, llm=settings_from_env(),
    )
    return section, records


def load_research_inputs(
    *,
    as_of: dt.date,
    proxy_urls: list[str] | None,
    use_network: bool,
    cache_dir: str | Path | None,
    cache_max_age_days: int,
    include_stocks: bool = True,
    enforce_minimum: bool = True,
) -> tuple[dict[str, object], dict[str, object] | None, list[dict[str, object]]]:
    """Load ETF (and optionally stock) bars, keeping per-symbol source and degradation records."""

    def _load(symbol: str) -> tuple[list[PriceBar], dict[str, object]]:
        return load_bars_with_provenance(
            symbol,
            as_of=as_of,
            use_network=use_network,
            proxy_urls=proxy_urls or [],
            cache_dir=cache_dir,
            cache_max_age_days=cache_max_age_days,
        )

    spy_bars, spy_record = _load("SPY")
    provenance = [spy_record]
    etf_bars: dict[str, list[PriceBar]] = {}
    etf_records = []
    for ticker in US_SECTOR_ETF_TICKERS:
        etf_bars[ticker], record = _load(ticker)
        etf_records.append(record)
    provenance += etf_records
    stock_screen = None
    if include_stocks:
        stock_screen, stock_records = _build_stocks(
            _load, spy_bars, as_of=as_of, use_network=use_network, cache_dir=cache_dir
        )
        provenance += stock_records
    if enforce_minimum:
        if not spy_bars:
            raise InsufficientMarketDataError("benchmark SPY has no price data")
        require_enough_data(etf_records, minimum=MIN_ETF_SYMBOLS_WITH_DATA, label="sector ETFs")
        if include_stocks:
            require_enough_data(stock_records, minimum=MIN_STOCK_SYMBOLS_WITH_DATA, label="stocks")
    sector_momentum = evaluate_sector_momentum(etf_bars, spy_bars, as_of=as_of, benchmark="SPY")
    return sector_momentum, stock_screen, provenance


def build_top3_candidates_for_report(
    report: dict[str, object],
    *,
    site_url: str,
) -> dict[str, object]:
    """Build structured Top-3 JSON matching the report's actual final_decisions."""

    as_of_iso = str(report.get("as_of") or "")
    report_url = f"{site_url.rstrip('/')}/{report_filename(report)}"
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    sector_momentum = report.get("sector_momentum") if isinstance(report.get("sector_momentum"), dict) else None
    if summary.get("source_mode") == "standalone_sector_etf" and sector_momentum is not None:
        return build_top3_candidates_export(
            as_of=as_of_iso,
            sector_momentum=sector_momentum,
            report_url=report_url,
        )

    # For non-standalone reports where legacy watchlist/events drove final_decisions,
    # keep candidates strictly aligned with the linked report's actual final_decisions.
    decisions = report.get("final_decisions") if isinstance(report.get("final_decisions"), dict) else {}
    recs = decisions.get("recommendations") if isinstance(decisions.get("recommendations"), list) else []
    regime = report.get("market_regime") if isinstance(report.get("market_regime"), dict) else {}
    market_regime_out = {
        "spy_vs_sma200_pct": regime.get("spy_vs_sma200_pct"),
        "above_sma200": regime.get("above_sma200"),
        "spy_realized_vol_20d": regime.get("spy_realized_vol_20d"),
        "label": str(regime.get("label") or "insufficient_data"),
        "absorption_ratio": regime.get("absorption_ratio"),
    }
    candidates_out = []
    for index, pick in enumerate(recs[:3], start=1):
        if not isinstance(pick, dict) or not pick.get("symbol"):
            continue
        reasons = pick.get("why_selected")
        reason_text = str(reasons[0]) if isinstance(reasons, list) and reasons else str(pick.get("prospect_summary") or "")
        candidates_out.append(
            {
                "as_of": as_of_iso,
                "ticker": str(pick["symbol"]).upper(),
                "exchange": "US",
                "rank": index,
                "reason": reason_text,
                "report_url": report_url,
                "tsmom_12m": pick.get("tsmom_12m"),
                "residual_momentum_rank": pick.get("residual_momentum_rank"),
                "execution_allowed": False,
            }
        )
    return {
        "schema_version": "1",
        "as_of": as_of_iso,
        "execution_allowed": False,
        "model_primary": str((sector_momentum or {}).get("model_primary") or "tsmom_12m"),
        "model_shadow": str((sector_momentum or {}).get("model_shadow") or "residual_momentum_12m"),
        "market_regime": market_regime_out,
        "candidates": candidates_out,
    }


def _load_locked_report(report_json: Path, as_of: dt.date) -> dict[str, object] | None:
    if not report_json.exists():
        return None
    try:
        existing = json.loads(report_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if isinstance(existing, dict) and str(existing.get("as_of", "")) == as_of.isoformat():
        return existing
    return None


def build_advisory_artifacts(
    *,
    as_of: dt.date,
    cadence: str,
    political_events_path: str | Path | None = None,
    political_watchlist_path: str | Path | None = None,
    ai_signal_path: str | Path | None = None,
    theme_momentum_path: str | Path | None = None,
    market_confirmation_path: str | Path | None = None,
    output_dir: str | Path,
    max_candidates: int = 12,
    market_benchmark: str = "SPY",
    market_max_symbols: int = 80,
    market_request_pause_seconds: float = 0.2,
    market_proxy_list: str | Path | None = None,
    market_proxy_urls: str = "",
    market_proxy_pool_url: str = "",
    market_use_network: bool = True,
    market_cache_dir: str | Path | None = None,
    market_cache_max_age_days: int = 14,
    monthly_review: bool = False,
    previous_report_path: str | Path | None = None,
    recommendation_review: bool = False,
    site_output_dir: str | Path | None = None,
    site_url: str = DEFAULT_SITE_URL,
    feed_title: str = DEFAULT_FEED_TITLE,
    recover_site_archive: bool = False,
    overwrite_existing: bool = False,
) -> BuildPipelineResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    resolved_political_events = existing_optional_path(political_events_path) if political_events_path else None
    if political_events_path and resolved_political_events is None:
        required_path(political_events_path, label="political events")
    resolved_political_watchlist = (
        existing_optional_path(political_watchlist_path) if political_watchlist_path else None
    )
    if political_watchlist_path and resolved_political_watchlist is None:
        required_path(political_watchlist_path, label="political watchlist")
    resolved_theme_momentum = existing_optional_path(theme_momentum_path)
    resolved_ai_signal = required_path(ai_signal_path, label="ai signal") if ai_signal_path else None

    is_standalone = not resolved_political_events and not resolved_political_watchlist
    proxy_urls = load_proxy_urls(
        proxy_list_path=market_proxy_list,
        proxy_urls_text=market_proxy_urls,
        proxy_pool_url=market_proxy_pool_url,
    )
    sector_momentum: dict[str, object] | None = None
    stock_screen: dict[str, object] | None = None
    data_provenance: list[dict[str, object]] | None = None
    report_json = output / f"advisory_report_{as_of.isoformat()}.json"
    existing_locked_report = None if overwrite_existing else _load_locked_report(report_json, as_of)
    if is_standalone and existing_locked_report is None:
        if market_benchmark.strip().upper() != "SPY":
            raise ValueError(f"sector_momentum requires benchmark='SPY', got {market_benchmark!r}")
        sector_momentum, stock_screen, data_provenance = load_research_inputs(
            as_of=as_of,
            proxy_urls=proxy_urls,
            use_network=market_use_network,
            cache_dir=market_cache_dir,
            cache_max_age_days=market_cache_max_age_days,
        )

    market_path = existing_optional_path(market_confirmation_path)
    if market_path is None:
        generated_market_path = output / f"market_confirmation_{as_of.isoformat()}.csv"
        market_path = build_market_confirmation_artifact(
            as_of=as_of,
            political_watchlist_path=resolved_political_watchlist,
            ai_signal_path=resolved_ai_signal,
            theme_momentum_path=resolved_theme_momentum,
            output_path=generated_market_path,
            benchmark=market_benchmark,
            max_symbols=market_max_symbols,
            request_pause_seconds=market_request_pause_seconds,
            proxy_list=market_proxy_list,
            proxy_urls_text=market_proxy_urls,
            proxy_pool_url=market_proxy_pool_url,
            use_network=market_use_network,
            cache_dir=market_cache_dir,
            cache_max_age_days=market_cache_max_age_days,
        )

    report_md = output / f"advisory_report_{as_of.isoformat()}.md"
    report_manifest = Path(f"{report_json}.manifest.json")

    locked_existing = existing_locked_report is not None
    if existing_locked_report is not None:
        report = existing_locked_report
        print(f"advisory_report_locked: preserving existing report for as_of={as_of.isoformat()}")

    if not locked_existing:
        report = build_advisory_report(
            as_of=as_of.isoformat(),
            cadence=cadence,
            political_events_path=resolved_political_events,
            political_watchlist_path=resolved_political_watchlist,
            ai_signal_path=resolved_ai_signal,
            theme_momentum_path=resolved_theme_momentum,
            market_confirmation_path=market_path,
            sector_momentum=sector_momentum,
            stock_screen=stock_screen,
            data_provenance=data_provenance,
            max_candidates=max_candidates,
        )
        write_json(report_json, report)
        write_text(report_md, render_markdown(report))
        write_report_manifest(
            report=report,
            report_path=report_json,
            markdown_path=report_md,
            manifest_path=report_manifest,
            repository=os.environ.get("GITHUB_REPOSITORY"),
            git_sha=os.environ.get("GITHUB_SHA"),
            run_id=os.environ.get("GITHUB_RUN_ID"),
            run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        )
    else:
        if not report_md.exists():
            write_text(report_md, render_markdown(report))
        if not report_manifest.exists():
            write_report_manifest(
                report=report,
                report_path=report_json,
                markdown_path=report_md,
                manifest_path=report_manifest,
                repository=os.environ.get("GITHUB_REPOSITORY"),
                git_sha=os.environ.get("GITHUB_SHA"),
                run_id=os.environ.get("GITHUB_RUN_ID"),
                run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
            )

    top3_payload = build_top3_candidates_for_report(report, site_url=site_url)
    top3_candidates_json = output / f"top3_candidates_{as_of.isoformat()}.json"
    top3_candidates_latest_json = output / "top3_candidates_latest.json"
    if not (locked_existing and top3_candidates_json.exists()):
        write_json(top3_candidates_json, top3_payload)
    write_json(top3_candidates_latest_json, top3_payload)

    monthly_review_json: Path | None = None
    monthly_review_md: Path | None = None
    if monthly_review:
        previous = None
        resolved_previous = existing_optional_path(previous_report_path)
        if resolved_previous:
            previous = json.loads(resolved_previous.read_text(encoding="utf-8"))
        review = build_monthly_review(
            current_report=report,
            previous_report=previous,
            current_report_path=report_json,
            previous_report_path=resolved_previous or "",
        )
        monthly_review_json = output / f"monthly_review_{as_of.isoformat()}.json"
        monthly_review_md = output / f"monthly_review_{as_of.isoformat()}.md"
        write_json(monthly_review_json, review)
        write_text(monthly_review_md, render_monthly_review_markdown(review))

    recovered_report_paths: list[Path] = []
    site_output: Path | None = Path(site_output_dir) if site_output_dir else None
    if site_output:
        if recover_site_archive:
            recovered_report_paths = recover_published_reports(
                site_url=site_url,
                history_dir=output / "history",
                current_as_of=as_of,
            )
        report_paths = [report_json, *recovered_report_paths]
    else:
        report_paths = [report_json]
    if site_output:
        report_paths = list(require_publish_candidates(report_json, recovered_report_paths).selected_paths)
        preflight_publish_destinations(report_paths)
    else:
        report_paths = unique_report_paths_by_content(report_paths)

    recommendation_review_json: Path | None = None
    recommendation_review_md: Path | None = None
    if recommendation_review:
        review = build_recommendation_review(
            report_paths=report_paths,
            as_of=as_of,
            benchmark=market_benchmark,
            cache_dir=market_cache_dir,
            cache_max_age_days=market_cache_max_age_days,
            use_network=False,
        )
        recommendation_review_json = output / f"recommendation_review_{as_of.isoformat()}.json"
        recommendation_review_md = output / f"recommendation_review_{as_of.isoformat()}.md"
        write_json(recommendation_review_json, review)
        write_text(recommendation_review_md, render_recommendation_review_markdown(review))

    if site_output:
        publish_reports(
            report_paths,
            site_output,
            site_url=site_url,
            feed_title=feed_title,
            mandatory_current=report_json,
            recovered_history=recovered_report_paths,
        )
        for path in report_paths:
            copy_if_different(Path(path), site_output / Path(path).name)
        copy_if_different(report_md, site_output / report_md.name)
        copy_if_different(report_manifest, site_output / report_manifest.name)
        # Emit/preserve dated top3_candidates_<as_of>.json for every published report
        # and point top3_candidates_latest.json strictly to the latest as_of (never regressing on backfills).
        loaded_for_export: list[tuple[str, bool, dict[str, object]]] = []
        for path in report_paths:
            loaded = json.loads(Path(path).read_text(encoding="utf-8"))
            rep_as_of = str(loaded.get("as_of") or "")
            if not rep_as_of:
                continue
            exported = build_top3_candidates_for_report(loaded, site_url=site_url)
            write_json(site_output / f"top3_candidates_{rep_as_of}.json", exported)
            is_v2 = isinstance(loaded.get("sector_momentum"), dict)
            loaded_for_export.append((rep_as_of, is_v2, exported))
        v2_exports = [item for item in loaded_for_export if item[1]]
        latest_pool = v2_exports or loaded_for_export
        if latest_pool:
            latest_export = max(latest_pool, key=lambda item: item[0])[2]
            write_json(site_output / "top3_candidates_latest.json", latest_export)
        else:
            copy_if_different(top3_candidates_json, site_output / top3_candidates_json.name)
            copy_if_different(top3_candidates_latest_json, site_output / top3_candidates_latest_json.name)
        if recommendation_review_json and recommendation_review_md:
            copy_if_different(recommendation_review_json, site_output / recommendation_review_json.name)
            copy_if_different(recommendation_review_md, site_output / recommendation_review_md.name)

    write_github_output({"as_of": as_of.isoformat(), "report_path": str(report_json)})
    return BuildPipelineResult(
        as_of=as_of,
        output_dir=output,
        report_json=report_json,
        report_md=report_md,
        report_manifest=report_manifest,
        market_confirmation=market_path,
        monthly_review_json=monthly_review_json,
        monthly_review_md=monthly_review_md,
        recommendation_review_json=recommendation_review_json,
        recommendation_review_md=recommendation_review_md,
        top3_candidates_json=top3_candidates_json,
        top3_candidates_latest_json=top3_candidates_latest_json,
        site_output_dir=site_output,
        recovered_report_count=len(recovered_report_paths),
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build advisory report, market confirmation, optional review, and optional site.")
    parser.add_argument("--as-of", required=True, help="Report date in YYYY-MM-DD format.")
    parser.add_argument("--cadence", required=True, choices=("daily", "weekly", "monthly"))
    parser.add_argument("--political-events", help="Optional political event CSV.")
    parser.add_argument("--political-watchlist", help="Optional political watchlist CSV.")
    parser.add_argument("--ai-signal", help="Research signal context JSON.")
    parser.add_argument("--theme-momentum", help="Theme momentum snapshot JSON. Missing files are skipped.")
    parser.add_argument("--market-confirmation", help="Optional prebuilt market confirmation CSV.")
    parser.add_argument("--output-dir", required=True, help="Output artifact directory.")
    parser.add_argument("--max-items", "--max-candidates", dest="max_candidates", type=int, default=12)
    parser.add_argument("--market-benchmark", default="SPY")
    parser.add_argument("--market-max-symbols", type=int, default=80)
    parser.add_argument("--market-request-pause-seconds", type=float, default=0.2)
    parser.add_argument("--market-proxy-list")
    parser.add_argument("--market-proxy-urls", default="")
    parser.add_argument("--market-proxy-pool-url", default="")
    parser.add_argument("--market-cache-dir")
    parser.add_argument("--market-cache-max-age-days", type=int, default=14)
    parser.add_argument("--market-no-network", action="store_true", help="Use theme momentum fallback only.")
    parser.add_argument("--monthly-review", action="store_true", help="Also write monthly review artifacts.")
    parser.add_argument("--previous-report", help="Optional previous advisory report JSON for monthly review.")
    parser.add_argument("--recommendation-review", action="store_true", help="Also write recommendation follow-up review artifacts.")
    parser.add_argument("--site-output-dir", help="Optional static site output directory.")
    parser.add_argument("--site-url", default=DEFAULT_SITE_URL)
    parser.add_argument("--feed-title", default=DEFAULT_FEED_TITLE)
    parser.add_argument("--recover-site-archive", action="store_true", help="Recover prior report JSONs from published site index.")
    parser.add_argument("--overwrite-existing", action="store_true", help="Allow overwriting an already-locked report for the same as_of.")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_arg_parser().parse_args(argv)
    result = build_advisory_artifacts(
        as_of=parse_date(args.as_of),
        cadence=args.cadence,
        political_events_path=args.political_events,
        political_watchlist_path=args.political_watchlist,
        ai_signal_path=args.ai_signal,
        theme_momentum_path=args.theme_momentum,
        market_confirmation_path=args.market_confirmation,
        output_dir=args.output_dir,
        max_candidates=args.max_candidates,
        market_benchmark=args.market_benchmark,
        market_max_symbols=args.market_max_symbols,
        market_request_pause_seconds=args.market_request_pause_seconds,
        market_proxy_list=args.market_proxy_list,
        market_proxy_urls=args.market_proxy_urls,
        market_proxy_pool_url=args.market_proxy_pool_url,
        market_use_network=not args.market_no_network,
        market_cache_dir=args.market_cache_dir,
        market_cache_max_age_days=args.market_cache_max_age_days,
        monthly_review=args.monthly_review,
        previous_report_path=args.previous_report,
        recommendation_review=args.recommendation_review,
        site_output_dir=args.site_output_dir,
        site_url=args.site_url,
        feed_title=args.feed_title,
        recover_site_archive=args.recover_site_archive,
        overwrite_existing=args.overwrite_existing,
    )
    print(
        "advisory_artifacts_built "
        f"as_of={result.as_of.isoformat()} report={result.report_json} site={result.site_output_dir or ''}"
    )


if __name__ == "__main__":
    main()
