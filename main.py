import argparse
import csv
import importlib.util
import logging
import json
import platform
import subprocess
import sys
import sqlite3
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import PackageNotFoundError, version as package_version
from pathlib import Path
from app.collectors.base import (
    CollectorBlocked,
    CollectorNoResults,
    CollectorNotImplemented,
    CollectorTransientError,
    CollectorUnrecognizedResults,
)
from app.config import Settings
from app.db.database import Database, safe_url
from app.export.exporter import export_csv
from app.leads.location_validator import (
    configured_aliases,
    detect_city_from_address,
    is_business_in_requested_city,
)
from app.leads.website_verifier import WebsiteStatus
from app.utils.logging import configure_logging
from app.utils.normalization import normalize_business_website, record_key
from app.utils.debug import DebugTrace
from app.website.analyzer import WebsiteAnalyzer
from app.leads.website_search import find_website_candidates
from app.site_check import analyze_url as run_url_analysis

logger = logging.getLogger(__name__)


def _prepare_lead_fields(organization, country, city, settings):
    organization.city = organization.city or city
    organization.requested_country = country
    organization.requested_city = city
    aliases = configured_aliases(settings.locations, country, city)
    if not organization.detected_city:
        organization.detected_city = detect_city_from_address(
            organization.address, city, aliases
        )
    organization.location_match = is_business_in_requested_city(
        country,
        city,
        organization.address,
        organization.detected_city,
        aliases,
    )
    organization.website = normalize_business_website(organization.website)
    if not organization.website:
        if organization.website_status not in {"WEBSITE_NOT_FOUND", "SEARCH_FAILED"}:
            organization.website_status = WebsiteStatus.NO_WEBSITE.value
    elif organization.website_status not in {
        WebsiteStatus.WEBSITE_VERIFIED.value,
        WebsiteStatus.WEBSITE_UNCERTAIN.value,
        WebsiteStatus.WEBSITE_BLOCKED.value,
    }:
        organization.website_status = WebsiteStatus.WEBSITE_FOUND.value
    return organization


def _find_and_analyze(organization, settings):
    analyzer = WebsiteAnalyzer(settings)
    original = analyzer.analyze(organization) if organization.website else None
    if original and original.website_status == WebsiteStatus.WEBSITE_VERIFIED.value:
        organization.apply(original)
        return organization
    if not settings.website.get("search_enabled", True):
        if original:
            organization.apply(original)
        return organization
    try:
        result = find_website_candidates(organization, settings)
    except Exception as exc:
        if original:
            organization.apply(original)
        else:
            organization.website_status = "SEARCH_FAILED"
        organization.website_search_notes = [f"Поиск не завершён: {type(exc).__name__}: {exc}"]
        return organization
    notes = list(result.notes)
    for url in result.urls:
        if url == organization.website:
            continue
        candidate = replace(organization, website=url, website_source="web_search")
        analysis = analyzer.analyze(candidate)
        if analysis.website_status == WebsiteStatus.WEBSITE_VERIFIED.value:
            candidate.apply(analysis)
            candidate.website_search_notes = notes + ["Сайт найден через поиск; совпадение телефона подтверждено"]
            return candidate
        notes.append(f"{url}: {analysis.website_status}")
    if original:
        organization.apply(original)
    else:
        organization.website_status = "WEBSITE_NOT_FOUND" if result.completed else "SEARCH_FAILED"
    organization.website_search_notes = notes + ["Подтверждённый официальный сайт не найден; отсутствие сайта не установлено"]
    return organization


def _analyze_job_leads(db, job_id, settings, country, city, trace):
    candidates = []
    recheck_hours = int(settings.website.get("recheck_after_hours", 168))
    for row in db.job_organizations(job_id):
        organization = db.row_to_organization(row)
        _prepare_lead_fields(organization, country, city, settings)
        db.save_organization(organization)
        if not organization.location_match:
            continue
        if db.website_analysis_is_fresh(row, recheck_hours):
            trace.event(
                "website.cache", "skipped", name=organization.name,
                analyzed_at=organization.website_analyzed_at,
            )
            continue
        candidates.append(organization)

    concurrency = max(1, min(3, int(settings.website.get("concurrency", 3))))
    analyzed = 0
    if not candidates:
        return analyzed
    logger.info(
        "[LEAD HUNTER] Анализ сайтов: %d, concurrency=%d", len(candidates), concurrency
    )
    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="website") as executor:
        futures = {
            executor.submit(_find_and_analyze, organization, settings): organization
            for organization in candidates
        }
        for future in as_completed(futures):
            organization = futures[future]
            try:
                analysis = future.result()
            except Exception as exc:
                logger.exception("[WEBSITE] Неожиданная ошибка анализа: %s", organization.website)
                organization.website_status = WebsiteStatus.WEBSITE_BLOCKED.value
                organization.website_analysis_error = str(exc)
            else:
                organization = analysis
            db.save_organization(organization)
            analyzed += 1
            trace.event(
                "website.analysis",
                "ok" if organization.website_status == WebsiteStatus.WEBSITE_VERIFIED.value else "skipped",
                name=organization.name,
                website=organization.website,
                website_status=organization.website_status,
                website_score=organization.website_score,
                lead_score=organization.lead_score,
                error=organization.website_analysis_error,
            )
    return analyzed


def collect(args, settings):
    if args.limit <= 0:
        raise SystemExit("Параметр --limit должен быть положительным числом.")
    if not args.city.strip() or not args.query.strip():
        raise SystemExit("Город и поисковый запрос не могут быть пустыми.")
    lead_mode = bool(getattr(args, "lead_hunter", False))
    country = str(getattr(args, "country", None) or settings.country).strip()
    aliases = configured_aliases(settings.locations, country, args.city)
    if lead_mode and not is_business_in_requested_city(
        country, args.city, args.city, args.city, aliases
    ):
        raise SystemExit(
            f"Локация {country} / {args.city} не настроена для строгой проверки Lead Hunter."
        )
    db = Database(settings.database_path)
    db.initialize()
    job = db.start_job(
        args.source, args.city, args.query, args.limit, fresh=args.fresh,
        country=country, mode="lead_hunter" if lead_mode else "collect",
    )
    known_keys = db.completed_item_keys(job["id"])
    repair_keys = set()
    if lead_mode:
        repair_keys = db.incomplete_location_item_keys(job["id"])
        known_keys -= repair_keys
    remaining = max(0, args.limit - len(known_keys))
    trace = DebugTrace(args.debug, settings.debug_dir)
    attempt_id = db.start_collection_attempt(job["id"], "playwright")
    counters = {"new_count": 0, "existing_seen_count": 0, "changed_count": 0,
                "checkpoint_skipped_count": len(known_keys), "duplicate_count": 0}
    collector = None

    def finish_attempt(outcome, error_summary=None):
        stats = getattr(collector, "stats", {}) if collector else {}
        if "unique_cards" in stats:
            db.update_job_stats(job["id"], found_count=stats["unique_cards"])
        db.finish_collection_attempt(
            attempt_id, outcome=outcome,
            network_requested=stats.get("network_requested", False),
            http_status=stats.get("http_status"), final_url=safe_url(stats.get("final_url")),
            captcha_detected=stats.get("captcha_detected", False), error_summary=error_summary,
            new_count=counters["new_count"], existing_seen_count=counters["existing_seen_count"],
            changed_count=counters["changed_count"],
            checkpoint_skipped_count=counters["checkpoint_skipped_count"] + stats.get("resume_skipped", 0),
            duplicate_count=counters["duplicate_count"] + stats.get("duplicate_count", 0),
        )
    logger.info(
        "[ЗАДАЧА #%d] Старт: источник=%s, город=%s, запрос=%s, лимит=%d, уже обработано=%d, осталось=%d",
        job["id"], args.source, args.city, args.query, args.limit, len(known_keys), remaining,
    )
    if repair_keys:
        logger.info(
            "[ЗАДАЧА #%d] Повторно читаем %d карточек без адреса для строгой проверки города",
            job["id"], len(repair_keys),
        )
    trace.event("job.start", job_id=job["id"], source=args.source, city=args.city,
                query=args.query, requested_limit=args.limit, completed=len(known_keys),
                remaining=remaining, fresh=args.fresh)
    if remaining == 0:
        db.update_job_stats(job["id"], found_count=len(known_keys))
        analyzed = _analyze_job_leads(
            db, job["id"], settings, country, args.city, trace
        ) if lead_mode else 0
        db.finish_job(job["id"])
        finish_attempt("completed_from_checkpoints")
        logger.info("[ЗАДАЧА #%d] Завершено: лимит уже достигнут.", job["id"])
        trace.event("job.finish", status="completed", reason="limit_already_reached")
        db.close()
        return f"Lead Hunter завершён, сайтов проанализировано: {analyzed}" if lead_mode else None
    if args.source == "2gis":
        from app.collectors.twogis import TwoGisCollector
        collector = TwoGisCollector(settings)
    else:
        from app.collectors.yandex import YandexMapsCollector
        collector = YandexMapsCollector()
    try:
        for organization in collector.collect(args.city, args.query, remaining, trace, known_keys):
            _prepare_lead_fields(organization, country, args.city, settings)
            key = record_key(organization.source, organization.source_id, organization.source_url,
                             organization.name, organization.phone, organization.address)
            if key not in repair_keys and db.item_done(job["id"], key):
                logger.info("[%s] Skipped duplicate: %s", args.source.upper(), organization.name)
                trace.event("db.duplicate", "skipped", key=key, name=organization.name)
                continue
            organization_id, inserted, changed = db.save_organization_and_item_with_change(
                job["id"], organization, key
            )
            counters["new_count"] += int(inserted)
            counters["existing_seen_count"] += int(not inserted)
            counters["changed_count"] += int(changed)
            trace.event("db.save", organization_id=organization_id, key=key, name=organization.name)
            trace.event("db.checkpoint", key=key)
            logger.info(
                "[2GIS] Сохранено: %s (%s)",
                organization.name or "Без названия",
                "новая запись" if inserted else "обновление",
            )
        db.update_job_stats(job["id"], found_count=collector.stats["unique_cards"])
        analyzed = _analyze_job_leads(
            db, job["id"], settings, country, args.city, trace
        ) if lead_mode else 0
        processed_total = len(db.completed_item_keys(job["id"]))
        final_status = "completed" if processed_total >= args.limit else "partial"
        final_message = None
        if final_status == "partial":
            final_message = (
                f"Собрано {processed_total} из {args.limit}; выдача источника закончилась раньше лимита"
            )
        db.finish_job(job["id"], final_status, final_message)
        logger.info(
            "[ЗАДАЧА #%d] Завершено: найдено=%d, сохранено=%d, пропущено ранее=%d, ошибок разбора=%d",
            job["id"], collector.stats["unique_cards"], collector.stats["yielded"],
            collector.stats["resume_skipped"], collector.stats["parse_failed"],
        )
        if lead_mode:
            logger.info("[LEAD HUNTER] Сайтов проанализировано: %d", analyzed)
        trace.event("job.finish", status=final_status, processed=processed_total,
                    requested=args.limit)
        finish_attempt(final_status)
    except CollectorBlocked as exc:
        logger.error("[%s] %s -- stopping collector safely", args.source.upper(), exc)
        db.finish_job(job["id"], "blocked", str(exc))
        trace.event("job.finish", "blocked", error=str(exc))
        finish_attempt("blocked_captcha" if getattr(exc, "reason", "") == "captcha" else "blocked_http",
                       type(exc).__name__)
    except CollectorNoResults as exc:
        logger.error("[%s] %s", args.source.upper(), exc)
        db.finish_job(job["id"], "no_results", str(exc))
        trace.event("job.finish", "no_results", error=str(exc))
        finish_attempt("no_results", type(exc).__name__)
    except CollectorUnrecognizedResults as exc:
        logger.error("[%s] Выдача есть, но карточки не распознаны", args.source.upper())
        db.finish_job(job["id"], "failed", "unrecognized_results")
        trace.event("job.finish", "failed", error="unrecognized_results")
        finish_attempt("unrecognized_results", type(exc).__name__)
    except CollectorTransientError as exc:
        logger.error("[%s] Временная ошибка источника после ограниченных повторов", args.source.upper())
        db.finish_job(job["id"], "failed", "transient_upstream_error")
        trace.event("job.finish", "failed", error="transient_upstream_error")
        finish_attempt("transient_error", type(exc).__name__)
    except CollectorNotImplemented as exc:
        logger.warning("[%s] Источник пока недоступен: %s", args.source.upper(), exc)
        db.finish_job(job["id"], "planned", str(exc))
        trace.event("job.finish", "planned", error=str(exc))
        finish_attempt("planned", type(exc).__name__)
    except Exception as exc:
        logger.exception("[%s] Collection failed", args.source.upper())
        db.finish_job(job["id"], "failed", str(exc))
        trace.event("job.finish", "failed", error=str(exc))
        finish_attempt("failed", type(exc).__name__)
        raise
    finally:
        db.close()


def lead_hunt(args, settings):
    args.source = "2gis"
    args.lead_hunter = True
    return collect(args, settings)


def export(args, settings):
    db = Database(settings.database_path)
    db.initialize()
    export_csv(db.organizations(), args.output)
    db.close()
    logger.info("Exported: %s", args.output)


def analyze_url(args, settings):
    result = run_url_analysis(settings, args.url)
    organization = result.organization
    print(
        f"URL CHECK OK: id={result.organization_id}; "
        f"Website Score={organization.website_score}; "
        "Lead Score=не рассчитывается без подтверждённых данных организации"
    )


def collect_batch(args, settings):
    with open(args.input, encoding="utf-8-sig") as source:
        for row_number, raw_line in enumerate(source, start=1):
            if not raw_line.strip() or raw_line.lstrip().startswith("#"):
                continue
            row = next(csv.reader([raw_line], delimiter="|")) if "|" in raw_line else next(csv.reader([raw_line]))
            if len(row) < 2:
                logger.warning("Skipping malformed row %d", row_number)
                continue
            namespace = argparse.Namespace(
                source=args.source,
                city=row[0].strip(),
                query=row[1].strip(),
                limit=args.limit,
                debug=args.debug,
                fresh=args.fresh,
                lead_hunter=False,
            )
            collect(namespace, settings)


def diagnose():
    checks = {
        "python_3_12": sys.version_info >= (3, 12),
        "playwright": importlib.util.find_spec("playwright") is not None,
        "yaml": importlib.util.find_spec("yaml") is not None,
    }
    for name, passed in checks.items():
        print(f"[{'OK' if passed else 'FAIL'}] {name}")
    if not all(checks.values()):
        raise SystemExit(1)


def diagnose_2gis(settings):
    """Emit safe diagnostics without creating directories or changing SQLite."""
    repo_root = Path(__file__).resolve().parent
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, capture_output=True,
            text=True, timeout=3, check=True,
        ).stdout.strip()
    except Exception:
        commit = None
    try:
        playwright_version = package_version("playwright")
    except PackageNotFoundError:
        playwright_version = None
    browser_version = None
    browser_installed = False
    browser_launch_ok = False
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            executable = Path(playwright.chromium.executable_path)
            browser_installed = executable.is_file()
            if browser_installed:
                options = {"headless": True}
                if settings.browser_executable_path:
                    options["executable_path"] = settings.browser_executable_path
                browser = playwright.chromium.launch(**options)
                try:
                    browser_version = browser.version
                    browser_launch_ok = True
                finally:
                    browser.close()
    except Exception:
        pass

    latest = None
    database_path = Path(settings.database_path)
    if not database_path.is_absolute():
        database_path = repo_root / database_path
    if database_path.is_file():
        try:
            uri = database_path.resolve().as_uri() + "?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=2) as connection:
                connection.row_factory = sqlite3.Row
                has_table = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='collection_attempts'"
                ).fetchone()
                if has_table:
                    row = connection.execute(
                        """SELECT id,method,started_at,finished_at,network_requested,http_status,
                                  final_url,captcha_detected,outcome,new_count,existing_seen_count,
                                  changed_count,checkpoint_skipped_count,duplicate_count
                           FROM collection_attempts ORDER BY id DESC LIMIT 1"""
                    ).fetchone()
                    latest = dict(row) if row else None
        except (OSError, sqlite3.Error):
            latest = {"available": False}

    payload = {
        "git_sha": commit,
        "os": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "python": platform.python_version(),
        "playwright": {"version": playwright_version, "chromium_installed": browser_installed,
                       "chromium_launch_ok": browser_launch_ok, "chromium_version": browser_version},
        "config": {"headless": bool(settings.headless),
                   "collector_headless": bool(settings.headless if settings.collector_headless is None
                                              else settings.collector_headless),
                   "timeout_ms": int(settings.timeout_ms),
                   "request_delay_seconds": float(settings.request_delay),
                   "selector_keys": sorted(settings.selectors.keys()),
                   "browser_executable_configured": bool(settings.browser_executable_path)},
        "last_attempt": latest,
        "note": "Read-only diagnostics; no 2GIS request was made.",
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def self_test(settings):
    trace = DebugTrace(True, settings.debug_dir)
    trace.event("selftest.start", python=sys.version)
    from app.selftest import run_self_test
    run_self_test(settings, trace)
    print(f"SELF-TEST OK: {trace.directory}")


def build_parser():
    parser = argparse.ArgumentParser(description="Local organization discovery MVP")
    parser.add_argument("--config", default="config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    collect_parser = sub.add_parser("collect")
    collect_parser.add_argument("--source", choices=("2gis", "yandex"), required=True)
    collect_parser.add_argument("--city", required=True)
    collect_parser.add_argument("--query", required=True)
    collect_parser.add_argument("--limit", type=int, default=3)
    collect_parser.add_argument("--debug", action="store_true")
    collect_parser.add_argument("--fresh", action="store_true",
                                help="начать сбор заново, очистив checkpoints этой задачи")
    lead_parser = sub.add_parser("lead-hunt", help="найти и проанализировать лиды с собственным сайтом")
    lead_parser.add_argument("--country", default="Россия")
    lead_parser.add_argument("--city", default="Краснодар")
    lead_parser.add_argument("--query", required=True)
    lead_parser.add_argument("--limit", type=int, default=3)
    lead_parser.add_argument("--debug", action="store_true")
    lead_parser.add_argument("--fresh", action="store_true")
    export_parser = sub.add_parser("export")
    export_parser.add_argument("--output", default="data/organizations.csv")
    url_parser = sub.add_parser(
        "analyze-url", help="технически проверить один URL без привязки к организации"
    )
    url_parser.add_argument("url")
    batch_parser = sub.add_parser("collect-batch")
    batch_parser.add_argument("input", help="CSV or pipe-delimited file: city,query")
    batch_parser.add_argument("--source", choices=("2gis", "yandex"), default="2gis")
    batch_parser.add_argument("--limit", type=int, default=3)
    batch_parser.add_argument("--debug", action="store_true")
    batch_parser.add_argument("--fresh", action="store_true")
    sub.add_parser("diagnose")
    sub.add_parser("diagnose-2gis", help="безопасная read-only диагностика окружения и последней попытки")
    sub.add_parser("self-test")
    web_parser = sub.add_parser("web", help="запустить локальное веб-приложение")
    web_parser.add_argument("--host", default="127.0.0.1")
    web_parser.add_argument("--port", type=int, default=8080)
    web_parser.add_argument("--open-browser", action="store_true", help="открыть интерфейс в браузере")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    settings = Settings.from_file(args.config)
    if args.command == "diagnose-2gis":
        diagnose_2gis(settings)
        return
    settings.prepare_directories()
    configure_logging(settings.log_path)
    if args.command == "collect":
        collect(args, settings)
    elif args.command == "lead-hunt":
        lead_hunt(args, settings)
    elif args.command == "export":
        export(args, settings)
    elif args.command == "analyze-url":
        analyze_url(args, settings)
    elif args.command == "collect-batch":
        collect_batch(args, settings)
    elif args.command == "diagnose":
        diagnose()
    elif args.command == "self-test":
        self_test(settings)
    elif args.command == "web":
        from app.web import run_web
        run_web(settings, collect, self_test, args.host, args.port, args.open_browser)


if __name__ == "__main__":
    main()
