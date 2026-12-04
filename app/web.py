import argparse
import csv
import io
import json
import logging
import re
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from app.db.database import BOOL_FIELDS, CONTACT_STATUSES, JSON_FIELDS, Database
from app.export.exporter import FIELDS
from app.leads.location_validator import configured_aliases, is_business_in_requested_city
from app.site_check import analyze_demo, analyze_url
from app.utils.normalization import normalize_business_website


logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).with_name("web_static")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def row_to_dict(row, exclude=()):
    excluded = set(exclude)
    result = {}
    for key in row.keys():
        if key in excluded:
            continue
        value = row[key]
        if key in JSON_FIELDS and value not in (None, ""):
            try:
                value = json.loads(value)
            except (TypeError, json.JSONDecodeError):
                value = []
        elif key in BOOL_FIELDS and value is not None:
            value = bool(value)
        result[key] = value
    return result


@dataclass
class TaskOutcome:
    status: str
    message: str


class WebApplication:
    def __init__(self, settings, collect_fn, self_test_fn):
        self.settings = settings
        self.collect_fn = collect_fn
        self.self_test_fn = self_test_fn
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="collector")
        self.tasks = {}
        self.lock = threading.Lock()
        self.collection_lock = threading.Lock()

    def database(self):
        database = Database(self.settings.database_path)
        database.initialize()
        return database

    def task_snapshot(self):
        with self.lock:
            return sorted(
                (dict(task) for task in self.tasks.values()),
                key=lambda task: task["created_at"],
                reverse=True,
            )[:30]

    def create_task(self, kind, title, target, *args):
        task_id = uuid4().hex[:10]
        task = {
            "id": task_id,
            "kind": kind,
            "title": title,
            "status": "queued",
            "message": "Ожидает запуска",
            "created_at": utc_now(),
            "started_at": None,
            "finished_at": None,
        }
        with self.lock:
            self.tasks[task_id] = task

        def runner():
            self.update_task(task_id, status="running", message="Выполняется", started_at=utc_now())
            try:
                result = target(*args)
                self.update_task(
                    task_id,
                    status=result.status if isinstance(result, TaskOutcome) else "completed",
                    message=result.message if isinstance(result, TaskOutcome) else result or "Успешно завершено",
                    finished_at=utc_now(),
                )
            except BaseException as exc:
                logger.exception("Web task %s failed", task_id)
                self.update_task(
                    task_id,
                    status="failed",
                    message=str(exc) or exc.__class__.__name__,
                    finished_at=utc_now(),
                )

        self.executor.submit(runner)
        return task

    def update_task(self, task_id, **changes):
        with self.lock:
            if task_id in self.tasks:
                self.tasks[task_id].update(changes)

    def run_collection(self, payload):
        if not self.collection_lock.acquire(blocking=False):
            return TaskOutcome("failed", "Другой сбор уже выполняется. Дождитесь его завершения.")
        try:
            return self._run_collection(payload)
        finally:
            self.collection_lock.release()

    def _run_collection(self, payload):
        namespace = argparse.Namespace(
            source=payload["source"],
            city=payload["city"].strip(),
            query=payload["query"].strip(),
            limit=int(payload["limit"]),
            debug=bool(payload.get("debug")),
            fresh=bool(payload.get("fresh")),
            country=payload.get("country", self.settings.country),
            lead_hunter=bool(payload.get("lead_hunter", True)),
        )
        result = self.collect_fn(namespace, self.settings)
        database = self.database()
        try:
            job = database.connection.execute(
                "SELECT * FROM collection_jobs WHERE source=? AND city=? AND query=?",
                (namespace.source, namespace.city, namespace.query),
            ).fetchone()
            if job:
                attempts = database.collection_attempts(job["id"])
                if attempts and attempts[0]["outcome"] == "completed_from_checkpoints":
                    return TaskOutcome("completed", "Лимит покрыт сохранёнными карточками. Нового запроса к 2ГИС не было.")
                return TaskOutcome(job["status"], job["last_error"] or result or
                                   f"Сохранено в задаче: {job['processed_count']}")
        finally:
            database.close()
        return result or f"Сбор завершён: {namespace.city} / {namespace.query}"

    def run_batch(self, payload):
        lines = payload["lines"]
        completed = 0
        errors = []
        for number, raw_line in enumerate(lines.splitlines(), start=1):
            raw_line = raw_line.strip()
            if not raw_line or raw_line.startswith("#"):
                continue
            delimiter = "|" if "|" in raw_line else ","
            row = next(csv.reader([raw_line], delimiter=delimiter))
            if len(row) < 2 or not row[0].strip() or not row[1].strip():
                errors.append(f"строка {number}")
                continue
            namespace = argparse.Namespace(
                source=payload["source"],
                city=row[0].strip(),
                query=row[1].strip(),
                limit=int(payload["limit"]),
                debug=bool(payload.get("debug")),
                fresh=bool(payload.get("fresh")),
                country=self.settings.country,
                lead_hunter=False,
            )
            outcome = self.run_collection(vars(namespace))
            if isinstance(outcome, TaskOutcome) and outcome.status == "blocked":
                return TaskOutcome("blocked", f"Пакет остановлен: {outcome.message}")
            if isinstance(outcome, TaskOutcome) and outcome.status != "completed":
                errors.append(f"строка {number}: {outcome.message}")
            completed += 1
        suffix = f"; пропущено: {', '.join(errors)}" if errors else ""
        if errors:
            return TaskOutcome("partial", f"Обработано запросов: {completed}{suffix}")
        return f"Обработано запросов: {completed}{suffix}"

    def run_self_test(self):
        self.self_test_fn(self.settings)
        return "Самопроверка завершена успешно"

    def run_site_check(self, url):
        result = analyze_url(self.settings, url)
        score = result.organization.website_score
        return f"Проверка URL завершена · Website Score: {score if score is not None else 'недостаточно данных'}"

    def run_demo(self, url):
        result = analyze_demo(self.settings, url)
        organization = result.organization
        return (
            f"DEMO готово · Website Score: {organization.website_score}; "
            f"Lead Score: {organization.lead_score}"
        )


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "OrganizationDiscovery/1.0"

    @property
    def app(self):
        return self.server.app

    def log_message(self, format_string, *args):
        logger.info("[WEB] %s - %s", self.address_string(), format_string % args)

    def send_bytes(self, content, content_type, status=HTTPStatus.OK, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, data, status=HTTPStatus.OK):
        content = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_bytes(content, "application/json; charset=utf-8", status)

    def send_error_json(self, message, status=HTTPStatus.BAD_REQUEST):
        self.send_json({"ok": False, "error": message}, status)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 1_000_000:
                raise ValueError("Некорректный размер запроса")
            payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Некорректный JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("Тело запроса должно быть JSON-объектом")
        return payload

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            return self.serve_static("index.html", "text/html; charset=utf-8")
        if path == "/styles.css":
            return self.serve_static("styles.css", "text/css; charset=utf-8")
        if path == "/app.js":
            return self.serve_static("app.js", "application/javascript; charset=utf-8")
        if path in {"/demo-site", "/demo-site/"}:
            return self.serve_static("demo_site.html", "text/html; charset=utf-8")
        if path == "/demo-site/about":
            return self.send_bytes(
                "<meta charset='utf-8'><h1>DEMO: информация</h1><p>Учебная локальная страница.</p>".encode("utf-8"),
                "text/html; charset=utf-8",
            )
        if path.startswith("/screenshots/"):
            filename = path.removeprefix("/screenshots/")
            if not re.fullmatch(r"[a-f0-9]{32}-(desktop|mobile)\.png", filename):
                return self.send_error_json("Снимок не найден", HTTPStatus.NOT_FOUND)
            image = self.app.settings.database_path.parent / "screenshots" / filename
            if not image.is_file():
                return self.send_error_json("Снимок не найден", HTTPStatus.NOT_FOUND)
            return self.send_bytes(image.read_bytes(), "image/png")
        if path == "/api/health":
            return self.send_json({"ok": True, "service": "organization-discovery", "time": utc_now()})
        if path == "/api/dashboard":
            return self.dashboard()
        if path == "/api/organizations":
            return self.organizations(parse_qs(parsed.query))
        if path.startswith("/api/organizations/"):
            return self.organization_details(path)
        if path.startswith("/api/jobs/"):
            return self.job_details(path)
        if path == "/api/logs":
            return self.logs(parse_qs(parsed.query))
        if path == "/download/organizations.csv":
            return self.download_csv()
        return self.send_error_json("Страница не найдена", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            payload = self.read_json()
            if parsed.path == "/api/collect":
                return self.start_collect(payload)
            if parsed.path == "/api/batch":
                return self.start_batch(payload)
            if parsed.path == "/api/analyze-site":
                return self.start_site_check(payload)
            if parsed.path == "/api/demo":
                return self.start_demo()
            if parsed.path == "/api/diagnose":
                return self.diagnose()
            if parsed.path == "/api/self-test":
                task = self.app.create_task("self-test", "Самопроверка", self.app.run_self_test)
                return self.send_json({"ok": True, "task": task}, HTTPStatus.ACCEPTED)
            if parsed.path.startswith("/api/organizations/") and parsed.path.endswith("/contacts"):
                return self.save_contact(payload, parsed.path)
            return self.send_error_json("Метод не найден", HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return self.send_error_json(str(exc))
        except Exception as exc:
            logger.exception("Web request failed")
            return self.send_error_json(str(exc), HTTPStatus.INTERNAL_SERVER_ERROR)

    def serve_static(self, name, content_type):
        path = STATIC_DIR / name
        if not path.exists():
            return self.send_error_json("Статический файл не найден", HTTPStatus.NOT_FOUND)
        self.send_bytes(path.read_bytes(), content_type)

    def dashboard(self):
        database = self.app.database()
        try:
            data = {
                "ok": True,
                "stats": database.dashboard_stats(),
                "jobs": [row_to_dict(row) for row in database.jobs(30)],
                "organizations": [row_to_dict(row, exclude=("source_url",)) for row in database.recent_organizations(15)],
                "tasks": self.app.task_snapshot(),
            }
        finally:
            database.close()
        self.send_json(data)

    def organizations(self, query):
        search = query.get("search", [""])[0]
        scores = {}
        for key in ("website_min", "website_max", "lead_min", "lead_max"):
            value = query.get(key, [None])[0]
            if value in (None, ""):
                continue
            try:
                score = int(value)
            except ValueError:
                return self.send_error_json(f"Фильтр {key} должен быть целым числом от 0 до 100")
            if not 0 <= score <= 100:
                return self.send_error_json(f"Фильтр {key} должен быть целым числом от 0 до 100")
            scores[key] = score
        try:
            limit = int(query.get("limit", ["100"])[0])
        except ValueError:
            limit = 100
        database = self.app.database()
        try:
            filters = {
                "lead_hunter": query.get("lead_hunter", ["0"])[0] not in {"0", "false"},
                "own_website": query.get("own_website", [""])[0] in {"1", "true"},
                **scores,
                "one_page": query.get("one_page", [""])[0] in {"1", "true"},
                "outdated": query.get("outdated", [""])[0] in {"1", "true"},
                "redesign": query.get("redesign", [""])[0] in {"1", "true"},
                "no_mobile": query.get("no_mobile", [""])[0] in {"1", "true"},
                "no_https": query.get("no_https", [""])[0] in {"1", "true"},
                "priority": query.get("priority", [""])[0],
                "contact_status": query.get("contact_status", [""])[0],
                "exclude_refused": query.get("exclude_refused", [""])[0] in {"1", "true"},
                "needs_callback": query.get("needs_callback", [""])[0] in {"1", "true"},
            }
            rows = [
                row_to_dict(row, exclude=("source_url",))
                for row in database.recent_organizations(limit, search, filters)
            ]
        finally:
            database.close()
        self.send_json({"ok": True, "organizations": rows})

    def organization_details(self, path):
        try:
            organization_id = int(path.removeprefix("/api/organizations/").strip("/"))
        except ValueError:
            return self.send_error_json("Некорректный идентификатор организации")
        database = self.app.database()
        try:
            row = database.organization(organization_id)
            if row is None:
                return self.send_error_json("Организация не найдена", HTTPStatus.NOT_FOUND)
            payload = row_to_dict(row, exclude=("source_url",))
            payload["contact"] = database.contact_state(organization_id)
            payload["contact_history"] = [dict(entry) for entry in database.contact_history(organization_id)]
        finally:
            database.close()
        self.send_json({"ok": True, "organization": payload})

    def job_details(self, path):
        try:
            job_id = int(path.removeprefix("/api/jobs/").strip("/"))
        except ValueError:
            return self.send_error_json("Некорректный идентификатор задачи")
        database = self.app.database()
        try:
            job = database.job(job_id)
            if job is None:
                return self.send_error_json("Задача не найдена", HTTPStatus.NOT_FOUND)
            payload = {
                "ok": True,
                "job": row_to_dict(job),
                "organizations": [
                    row_to_dict(row, exclude=("source_url",)) for row in database.job_organizations(job_id)
                ],
                "attempts": [dict(row) for row in database.collection_attempts(job_id)],
            }
        finally:
            database.close()
        self.send_json(payload)

    def save_contact(self, payload, path):
        try:
            organization_id = int(path.removeprefix("/api/organizations/").removesuffix("/contacts").strip("/"))
        except ValueError:
            return self.send_error_json("Некорректный идентификатор организации")
        status = str(payload.get("status", "")).strip()
        if status not in CONTACT_STATUSES:
            return self.send_error_json("Выберите допустимый статус обращения")
        dates = {}
        for field in ("contacted_at", "next_contact_at"):
            value = str(payload.get(field, "")).strip() or None
            if value:
                try:
                    datetime.fromisoformat(value)
                except ValueError:
                    return self.send_error_json(f"Поле {field} должно содержать корректную дату")
            dates[field] = value
        comment = str(payload.get("comment", "")).strip() or None
        assignee = str(payload.get("assignee", "")).strip() or None
        if comment and len(comment) > 4000:
            return self.send_error_json("Комментарий не должен превышать 4000 символов")
        if assignee and len(assignee) > 120:
            return self.send_error_json("Имя ответственного не должно превышать 120 символов")
        database = self.app.database()
        try:
            state = database.save_contact_interaction(
                organization_id, status=status, contacted_at=dates["contacted_at"],
                comment=comment, assignee=assignee, next_contact_at=dates["next_contact_at"],
            )
            history = [dict(entry) for entry in database.contact_history(organization_id)]
        except ValueError as exc:
            return self.send_error_json(str(exc), HTTPStatus.NOT_FOUND if "не найдена" in str(exc) else HTTPStatus.BAD_REQUEST)
        finally:
            database.close()
        self.send_json({"ok": True, "contact": state, "history": history})

    def logs(self, query):
        try:
            limit = max(10, min(int(query.get("limit", ["150"])[0]), 1000))
        except ValueError:
            limit = 150
        path = self.app.settings.log_path
        if not path.exists():
            lines = []
        else:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
        self.send_json({"ok": True, "lines": lines})

    def download_csv(self):
        database = self.app.database()
        try:
            rows = database.organizations()
            output = io.StringIO(newline="")
            writer = csv.DictWriter(output, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows({field: row[field] for field in FIELDS} for row in rows)
            content = ("\ufeff" + output.getvalue()).encode("utf-8")
        finally:
            database.close()
        self.send_bytes(
            content,
            "text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="organizations.csv"'},
        )

    def validate_collection(self, payload):
        source = payload.get("source", "2gis")
        country = str(payload.get("country", self.app.settings.country)).strip()
        city = str(payload.get("city", "")).strip()
        query = str(payload.get("query", "")).strip()
        lead_hunter = bool(payload.get("lead_hunter", True))
        try:
            limit = int(payload.get("limit", 3))
        except (TypeError, ValueError) as exc:
            raise ValueError("Лимит должен быть числом") from exc
        if source not in {"2gis", "yandex"}:
            raise ValueError("Неизвестный источник")
        if not city or not query:
            raise ValueError("Заполните город и поисковый запрос")
        if not 1 <= limit <= 5000:
            raise ValueError("Лимит должен быть от 1 до 5000")
        if lead_hunter:
            aliases = configured_aliases(self.app.settings.locations, country, city)
            if source != "2gis" or not is_business_in_requested_city(
                country, city, city, city, aliases
            ):
                raise ValueError("Для Lead Hunter выберите настроенную локацию Россия / Краснодар и 2ГИС")
        return {
            "source": source,
            "country": country,
            "city": city,
            "query": query,
            "limit": limit,
            "debug": bool(payload.get("debug")),
            "fresh": bool(payload.get("fresh")),
            "lead_hunter": lead_hunter,
        }

    def start_collect(self, payload):
        payload = self.validate_collection(payload)
        task = self.app.create_task(
            "lead-hunt" if payload["lead_hunter"] else "collect",
            f"Lead Hunter · {payload['city']} · {payload['query']}" if payload["lead_hunter"]
            else f"{payload['city']} · {payload['query']}",
            self.app.run_collection,
            payload,
        )
        self.send_json({"ok": True, "task": task}, HTTPStatus.ACCEPTED)

    def start_batch(self, payload):
        lines = str(payload.get("lines", "")).strip()
        if not lines:
            raise ValueError("Добавьте строки в формате: город|запрос")
        try:
            limit = int(payload.get("limit", 3))
        except (TypeError, ValueError) as exc:
            raise ValueError("Лимит должен быть числом") from exc
        if not 1 <= limit <= 5000:
            raise ValueError("Лимит должен быть от 1 до 5000")
        cleaned = {
            "source": payload.get("source", "2gis"),
            "lines": lines,
            "limit": limit,
            "debug": bool(payload.get("debug")),
            "fresh": bool(payload.get("fresh")),
        }
        task = self.app.create_task("batch", "Пакетный сбор", self.app.run_batch, cleaned)
        self.send_json({"ok": True, "task": task}, HTTPStatus.ACCEPTED)

    def start_site_check(self, payload):
        url = str(payload.get("url", "")).strip()
        normalized = normalize_business_website(url)
        if not normalized:
            raise ValueError("Введите URL самостоятельного сайта, например https://example.com")
        task = self.app.create_task(
            "site-check",
            f"Проверка сайта · {urlparse(normalized).hostname}",
            self.app.run_site_check,
            normalized,
        )
        self.send_json({"ok": True, "task": task}, HTTPStatus.ACCEPTED)

    def start_demo(self):
        demo_url = getattr(self.app, "demo_url", None)
        if not demo_url:
            raise ValueError("DEMO URL не настроен")
        task = self.app.create_task(
            "demo", "DEMO · полный анализ сайта", self.app.run_demo, demo_url
        )
        self.send_json({"ok": True, "task": task}, HTTPStatus.ACCEPTED)

    def diagnose(self):
        checks = {
            "Python 3.12+": __import__("sys").version_info >= (3, 12),
            "Playwright": find_spec("playwright") is not None,
            "PyYAML": find_spec("yaml") is not None,
            "База данных": self.app.settings.database_path.exists(),
            "Каталог логов": self.app.settings.log_path.parent.exists(),
        }
        self.send_json({"ok": all(checks.values()), "checks": checks})


def run_web(settings, collect_fn, self_test_fn, host="127.0.0.1", port=8080, open_browser=False):
    application = WebApplication(settings, collect_fn, self_test_fn)
    server = ThreadingHTTPServer((host, port), RequestHandler)
    actual_port = server.server_address[1]
    application.demo_url = f"http://127.0.0.1:{actual_port}/demo-site/"
    server.app = application
    address = f"http://{host}:{actual_port}/"
    logger.info("[WEB] Приложение запущено: %s", address)
    print(f"Lead Hunter: {address}\nStop: Ctrl+C", flush=True)
    if open_browser:
        import webbrowser
        threading.Timer(0.5, webbrowser.open, args=(address,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("[WEB] Остановка сервера")
    finally:
        application.executor.shutdown(wait=False, cancel_futures=True)
        server.server_close()
