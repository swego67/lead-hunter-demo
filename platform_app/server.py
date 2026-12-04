"""Loopback workspace. Optional personal Places preview; no message sending."""
import csv
import io
import json
import logging
import re
import threading
import time
import uuid
import hmac
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from .domain import CONTACT_STATUSES, PRESENCE, csv_cell, draft_message, prepare_company, text, website_url
from .version import VERSION
from .fixtures import companies as fixture_companies
from .google_places import SCENARIOS, PlacesError, Search, search_places, synthetic_transport
from .google_access import GoogleAccess
from .storage import Store, DraftConflict, now
from .analysis_jobs import AnalysisJobs
from .screenshots import Screenshots
from .lead_assessment import METHODS
from .demo_templates import catalog, template_preview, validate_config, render_demo as render_demo_layout
from .demo_export import static_package
from .site_brief import build_site_prompt
from .goat_import import is_goat_export, goat_record
from .table_files import decode_xlsx, xlsx_bytes
from .contacts import DOMAINS, contact_methods
from .publications import DemoReader, PublicationConflict
from .local_server import create_local_server
from .ai_api import AIAPI
from .ai_operations import AIOperationConflict, AILimitReached
from .sales_workspace import SalesConflict
from .cloud_messages import RateLimited
from .parser_workspace import ParserEngine
from .company_facts import FactEnricher
from .demo_wizard import build_prompt as wizard_prompt, parse_response as wizard_response

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).with_name("static")
REACT_DIST = Path(__file__).with_name('react_dist')
logger = logging.getLogger(__name__)


class Workspace(AnalysisJobs):
    def __init__(self, path, google_access=None):
        self.store = Store(path)
        from .portfolio import initialize as initialize_portfolio
        initialize_portfolio(self.store)
        from .cloud_messages import CloudMessages
        self.cloud_messages=CloudMessages(self.store)
        from .outreach_campaigns import OutreachCampaigns
        self.outreach=OutreachCampaigns(self.store,self.cloud_messages)
        from .review_refresh import ReviewRefresh
        self.review_refresh=ReviewRefresh(self.store)
        from .hosted_demos import initialize as initialize_hosted
        initialize_hosted(self.store)
        self.ai = AIAPI(self.store)
        self.screenshots = Screenshots(self.store)
        self.google_access = google_access if google_access is not None else GoogleAccess()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="workspace-analysis")
        self.analysis_lock = threading.Lock()
        self.analysis_state_lock = threading.RLock()
        self.active_analyses = {}
        self.closing = False
        self.demo_previews = {}
        self.demo_preview_lock = threading.Lock()
        self.image_upload_lock = threading.Lock()
        self.base_url = ""
        self.demo_reader=DemoReader(self.store.path)
        self.parser=ParserEngine(self.store)
        self.facts=FactEnricher(self.store)

    def demo_preview(self, company, payload):
        config=validate_config(payload.get('title',company['name']),payload.get('description',''),payload,incomplete=True)
        rendered=render_demo_layout(company,config)
        with self.demo_preview_lock:
            self.demo_previews={k:v for k,v in self.demo_previews.items() if v[0]>time.monotonic()}
            while len(self.demo_previews)>=8:
                self.demo_previews.pop(next(iter(self.demo_previews)))
            token=uuid.uuid4().hex
            self.demo_previews[token]=(time.monotonic()+300,rendered)
        return '/demo-draft/'+token

    def demo_preview_html(self, token):
        with self.demo_preview_lock:
            value=self.demo_previews.get(token)
            if value is None or value[0]<=time.monotonic():
                self.demo_previews.pop(token,None)
                raise LookupError('Предпросмотр истёк. Обновите его в редакторе.')
            return value[1]

    def close(self):
        self.review_refresh.close()
        self.outreach.close()
        self.cloud_messages.close()
        self.facts.close()
        self.parser.close()
        self.demo_reader.close()
        with self.analysis_state_lock:
            self.closing=True
            for event in self.active_analyses.values():event.set()
        self.executor.shutdown(wait=True, cancel_futures=False)

    def delete_screenshots(self,payload,company_id=None):
        if payload.get('confirm_delete') is not True:
            raise ValueError('Подтвердите удаление снимков')
        if not self.analysis_lock.acquire(blocking=False):
            raise ValueError('Дождитесь завершения или остановки анализа перед очисткой снимков')
        try:
            if company_id is not None:self.store.company(company_id)
            scope='company' if company_id is not None else payload.get('scope')
            if company_id is None and scope not in ('older','orphans'):
                raise ValueError('Выберите снимки старше 30 дней или неиспользуемые снимки')
            return self.screenshots.delete(scope,payload.get('expected_token'),company_id)
        finally:self.analysis_lock.release()

    def backup(self, payload):
        if payload.get('confirm_backup') is not True:
            raise ValueError('Подтвердите создание резервной копии')
        if not self.analysis_lock.acquire(blocking=False):
            raise ValueError('Дождитесь завершения или остановки анализа перед резервированием')
        try:
            from .backups import create_backup
            result = create_backup(self.store, self.store.path.parent / 'backups')
            return {**result, 'download_url': '/backups/' + result['filename']}
        finally:
            self.analysis_lock.release()

    def search(self, payload):
        if payload.get("source") == "google-test":
            return self.search_google_test(payload)
        if payload.get("source") == "google":
            return self.search_google(payload)
        if payload.get("source", "demo") != "demo":
            raise ValueError("В новой версии подключён только вымышленный тестовый набор. Для своих данных используйте импорт.")
        limit = payload.get("limit", 12)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("Лимит должен быть целым числом от 1 до 50")
        filters = {key: text(payload.get(key), key, 160).casefold() for key in ("city", "country", "query")}
        rows = fixture_companies()
        for key in ("city", "country"):
            if filters[key]:
                rows = [r for r in rows if filters[key] in r[key].casefold()]
        if filters["query"]:
            rows = [r for r in rows if filters["query"] in (r["name"] + " " + r["category"]).casefold()]
        return self.store.import_companies(rows[:limit], "Поиск · вымышленный тестовый набор", "demo-search")

    def google_status(self):
        access = self.google_access
        return {**access.public_status(), "scenarios": SCENARIOS,
                "usage": self.store.source_usage("google", access.daily_limit, access.monthly_limit)}

    def search_google(self, payload):
        self.google_access.check()
        search = Search.parse(payload)
        if payload.get("confirm_external_request") is not True:
            raise ValueError("Подтвердите один внешний запрос Google перед запуском")
        job_id = self.store.add_job("google", "Google Places · личный просмотр")
        details = {"source": "google", "parameters": search.body(), "external_network_requested": False,
                   "cost": 0, "saved_companies": 0, "request_attempts": 0,
                   "events": ["Параметры и серверный доступ проверены"]}
        try:
            try:
                self.store.reserve_source_attempt("google", self.google_access.daily_limit, self.google_access.monthly_limit)
            except ValueError as exc:
                details.update(error_code="local_limit", error=str(exc))
                self.store.finish_job(job_id, "failed", details)
                return {"job_id": job_id, "search_status": "failed", "results": [], **details}
            # Reservation stays consumed on errors/timeouts/crashes. Billing can be
            # incurred even when no successful response arrives. Never call it free.
            details.update(external_network_requested=True, cost=None, request_attempts=1,
                           estimated_usd_without_free_tier="0.035", sku="Text Search Enterprise")
            self.store.finish_job(job_id, "running", details)
            results = search_places(search, self.google_access.transport())
            details.update(result_count=len(results))
            details["events"].extend(["Один запрос Places выполнен без повторов", "Результат передан только для временного просмотра"])
            self.store.finish_job(job_id, "completed", details)
            return {"job_id": job_id, "search_status": "completed" if results else "empty", "results": results, **details}
        except PlacesError as exc:
            details.update(error_code=exc.code, error=str(exc))
            details["events"].append("Обработка остановлена без повтора и замены источника")
        except Exception:
            details.update(error_code="internal", error="Не удалось завершить поиск. Исходный ответ не сохранён.")
        self.store.finish_job(job_id, "failed", details)
        return {"job_id": job_id, "search_status": "failed", "results": [], **details}

    def search_google_test(self, payload):
        search = Search.parse(payload)
        scenario = payload.get("scenario", "success")
        if not isinstance(scenario, str) or scenario not in SCENARIOS:
            raise ValueError("Выберите допустимый тестовый сценарий")
        job_id = self.store.add_job("google-test", "Google · тест адаптера, вымышленные ответы")
        details = {"source": "google-test", "scenario": scenario, "parameters": search.body(),
                   "external_network_requested": False, "cost": 0, "saved_companies": 0,
                   "events": ["Параметры проверены", "Выбран синтетический транспорт; Google не вызывается"]}
        try:
            try:
                details["quota"] = self.store.reserve_source_attempt("google-test")
            except ValueError:
                details.update(error_code="local_limit", error="Локальный лимит тестов Google исчерпан: 20 запусков в день и 100 в месяц (UTC).")
                self.store.finish_job(job_id, "failed", details)
                return {"job_id": job_id, "search_status": "failed", "results": [], **details}
            self.store.finish_job(job_id, "running", details)
            results = search_places(search, synthetic_transport(scenario))
            details.update(result_count=len(results))
            details["events"].extend(["Ответ адаптера проверен", "Карточки показаны без сохранения в CRM и CSV"])
            self.store.finish_job(job_id, "completed", details)
            # Results live only in this response/browser memory, never in job payload.
            return {"job_id": job_id, "search_status": "completed" if results else "empty", "results": results, **details}
        except PlacesError as exc:
            details.update(error_code=exc.code, error=str(exc))
            details["events"].append("Обработка остановлена без автоматического повтора")
            self.store.finish_job(job_id, "failed", details)
            return {"job_id": job_id, "search_status": "failed", "results": [], **details}
        except Exception:
            # Do not log transport exceptions: they can contain credentials/provider data.
            details.update(error_code="internal", error="Внутренняя ошибка теста адаптера. Ответ не сохранён.")
            self.store.finish_job(job_id, "failed", details)
            return {"job_id": job_id, "search_status": "failed", "results": [], **details}

    def prepare_records(self, payload):
        records = payload.get("records")
        goat_csv = False
        if 'xlsx_base64' in payload:
            if set(payload)!={'xlsx_base64'}:raise ValueError('XLSX нельзя смешивать с другими данными импорта')
            records=decode_xlsx(payload['xlsx_base64'])
            goat_csv=is_goat_export(list(records[0]))
        if "csv_text" in payload:
            raw = text(payload["csv_text"], "CSV", 900_000, True).lstrip("\ufeff")
            try:
                dialect = csv.Sniffer().sniff(raw[:4000], delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
            goat_csv = is_goat_export(reader.fieldnames)
            records = list(reader)
            if {'source_website','lead_assessment_state','is_demo'}.issubset(reader.fieldnames or []):
                records=[{k:(v[1:] if isinstance(v,str) and v.startswith("'" ) and v[1:].lstrip().startswith(("=","+","-","@")) else v) for k,v in row.items()} for row in records]
        if not isinstance(records, list) or not 1 <= len(records) <= 5000:
            raise ValueError("Добавьте от 1 до 5000 компаний за один импорт")
        prepared = []
        for index, record in enumerate(records, 1):
            try:
                if goat_csv:
                    record = goat_record(record)
                demo=isinstance(record,dict) and record.get('is_demo') in (True,'true','True','1','DEMO')
                prepared.append(prepare_company(record,demo=demo))
            except ValueError as exc:
                raise ValueError(f"Запись {index}: {exc}") from exc
        return prepared

    def import_records(self,payload):
        return self.store.import_companies(self.prepare_records(payload), "Импорт · сведения из таблицы")



class Handler(BaseHTTPRequestHandler):
    server_version = "LeadHunter/0.1"

    @property
    def workspace(self):
        return self.server.workspace

    def log_message(self, format, *args):
        # Log status only: URLs/payloads can contain private imported text.
        logger.info("HTTP response %s", args[1] if len(args) > 1 else "")

    def local_request(self):
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in hosts:
            return False
        token=getattr(self.server,'desktop_token',None)
        if token and urlsplit(self.path).path not in ('/fixture-site/','/fixture-site/about'):
            supplied=self.headers.get('X-Lead-Hunter-Session','')
            if not re.fullmatch('[a-f0-9]{64}',supplied) or not hmac.compare_digest(supplied,token):
                return False
        origin = self.headers.get("Origin")
        return not origin or origin == "http://" + self.headers.get("Host", "")

    def send(self, body, content_type="application/json; charset=utf-8", status=200, headers=None, demo=False, csp=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        try:
            self.send_body(body, content_type, status, headers, demo, csp)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Navigation/reload may close TCP during headers or body (WinError
            # 10053 included). Never try another response on that connection.
            self.close_connection = True

    def send_body(self, body, content_type, status, headers, demo, csp):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        policy = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox; base-uri 'none'; form-action 'none'; frame-src 'none'; object-src 'none'" if demo else
                  "default-src 'self'; img-src 'self' data:; font-src 'self'; style-src 'self'; script-src 'self'; frame-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if not demo and urlsplit(getattr(self,'path','')).path in ('/react/','/react'):
            policy=policy.replace("img-src 'self' data:","img-src 'self' data: https://tile.openstreetmap.org")
        self.send_header("Content-Security-Policy", csp or policy)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def error(self, message, status=400):
        return self.send({"ok": False, "error": message}, status=status)

    def reject_post(self, message, status):
        """Return the rejection, then drain a bounded body before closing TCP.

        Closing on an unread, already-sent request body can reset the connection
        on Windows and hide the JSON error. No rejected payload is parsed or run.
        """
        self.error(message,status)
        self.wfile.flush()
        self.close_connection=True
        previous_timeout=self.connection.gettimeout()
        try:
            length=int(self.headers.get('Content-Length','0'))
            if 0<length<=1_000_000 and not self.headers.get('Transfer-Encoding'):
                deadline=time.monotonic()+1
                while length:
                    remaining=deadline-time.monotonic()
                    if remaining<=0:
                        break
                    self.connection.settimeout(remaining)
                    part=self.rfile.read1(min(length,65536))
                    if not part:
                        break
                    length-=len(part)
        except (ValueError,OSError):
            pass
        finally:
            self.connection.settimeout(previous_timeout)

    def do_GET(self):
        if not self.local_request():
            return self.error("Этот сервер доступен только через свой локальный адрес", 403)
        try:
            self.get()
        except (LookupError, FileNotFoundError):
            self.error("Запись или файл не найден", 404)
        except (PublicationConflict, SalesConflict) as exc:
            self.error(str(exc), 409)
        except ValueError as exc:
            self.error(str(exc))
        except Exception:
            logger.exception("Workspace read failed")
            self.error("Не удалось получить данные. Подробности в локальном журнале.", 500)

    def get(self):
        request_url = urlsplit(self.path)
        path = request_url.path
        outreach_match=re.fullmatch(r'/api/outreach/([a-f0-9]{32})',path)
        if outreach_match:return self.send(self.workspace.outreach.read(outreach_match[1]))
        if path == '/api/outreach':return self.send(self.workspace.outreach.read())
        if path == '/api/help':
            from .help_center import categories
            return self.send({'ok':True,'categories':categories()})
        if path == '/api/portfolio':
            from .portfolio import read
            return self.send(read(self.workspace.store))
        portfolio_file=re.fullmatch(r'/api/portfolio/([a-f0-9]{32})/file',path)
        if portfolio_file:
            from .portfolio import attachment
            from urllib.parse import quote
            filename,content=attachment(self.workspace.store,portfolio_file[1])
            return self.send(content,'application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(filename,safe='')})
        if path == '/api/hosting/settings':
            from .hosted_demos import settings
            return self.send(settings(self.workspace.store))
        hosted=re.fullmatch(r'/api/companies/([1-9][0-9]*)/hosted-demos',path)
        if hosted:
            from .hosted_demos import read
            return self.send(read(self.workspace.store,int(hosted[1])))
        review_refresh=re.fullmatch(r'/api/companies/([1-9][0-9]*)/map-reviews',path)
        if review_refresh:return self.send(self.workspace.review_refresh.read(int(review_refresh[1])))
        if path == '/api/cloud-ai/status':return self.send(self.workspace.cloud_messages.status())
        cloud_latest=re.fullmatch(r'/api/companies/([1-9][0-9]*)/cloud-message/latest',path)
        if cloud_latest:return self.send(self.workspace.cloud_messages.latest(int(cloud_latest[1])))
        local_message=re.fullmatch(r'/api/companies/([1-9][0-9]*)/cloud-message/([a-f0-9]{32})',path)
        if local_message:return self.send(self.workspace.cloud_messages.read(int(local_message[1]),local_message[2]))
        if path == '/api/experience':
            from .experience import load
            return self.send({'ok':True,'settings':load(self.workspace.store)})
        if path == '/api/location':
            from .location import locate
            q=parse_qs(request_url.query)
            if set(q)-{'lat','lon'} or any(len(v)!=1 for v in q.values()):raise ValueError('Некорректное местоположение')
            return self.send(locate(q.get('lat',[None])[0],q.get('lon',[None])[0]))
        if path == '/api/location/search':
            from .location import search_city
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)!={'q'} or len(query['q'])!=1:raise ValueError('Введите название населённого пункта')
            return self.send(search_city(query['q'][0]))
        if path == '/api/system':
            from .version import VERSION as __version__,BUILD
            from datetime import datetime,timezone
            from .hosted_demos import config,check_version
            update={'configured':bool(config(self.workspace.store).get('url')),'message':'Нажмите «Проверить версию», чтобы свериться с опубликованной сборкой.'}
            if parse_qs(request_url.query).get('check_updates')==['1']:
                try:update=check_version(self.workspace.store)
                except Exception:update={'configured':True,'message':'Сервер версий недоступен. Установленная сборка продолжает работать; повторите позже.'}
            return self.send({'ok':True,'version':__version__,'build':BUILD,'checked_at':datetime.now(timezone.utc).isoformat(),'data_directory':str(self.workspace.store.path.parent),'logs_directory':str(self.workspace.store.path.parent/'logs'),'update_configured':update['configured'],'update_message':update['message'],'update':update})
        if path == '/api/weather':
            from .weather import current_weather
            query = parse_qs(request_url.query)
            if set(query) != {'lat','lon'} or any(len(v)!=1 for v in query.values()):
                raise ValueError('Укажите координаты погоды')
            return self.send(current_weather(query['lat'][0],query['lon'][0]))
        card=re.fullmatch(r'/(api/companies|demo-card|demo-qr)/([1-9][0-9]*)(/demo-card)?',path)
        if card and ((card[1]=='api/companies' and card[3]) or (card[1]!='api/companies' and not card[3])):
            from .demo_card import demo_card,card_html
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)!={'revision'} or len(query['revision'])!=1 or not re.fullmatch(r'[1-9][0-9]{0,15}',query['revision'][0]):
                raise ValueError('Укажите одну ревизию внешнего адреса')
            value=demo_card(self.workspace.store,int(card[2]),int(query['revision'][0]))
            if card[1]=='api/companies':return self.send({'ok':True,'card':value})
            if card[1]=='demo-qr':
                import base64
                return self.send(base64.b64decode(value['qr_png'].split(',',1)[1]),'image/png',headers={'Content-Disposition':f'attachment; filename="demo-{card[2]}-r{value["external_revision"]}.png"'})
            return self.send(card_html(value).encode('utf-8'),'text/html; charset=utf-8',csp="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if path == '/api/ai/policy':
            if request_url.query:
                raise ValueError('Чтение политики ИИ не принимает параметры')
            return self.send({'ok': True, 'policy': self.workspace.ai.policy()})
        ai = re.fullmatch(r'/api/companies/([1-9][0-9]*)/ai-operations(?:/([a-f0-9]{32}))?', path)
        if ai:
            if request_url.query:
                raise ValueError('Чтение ИИ-операций не принимает параметры')
            cid, operation_id = int(ai[1]), ai[2]
            result = self.workspace.ai.read(cid, operation_id)
            return self.send({'ok': True, **({'operation': result} if operation_id else result)})
        if path in ('/react', '/legacy'):
            target = path + '/' + ('?' + request_url.query if request_url.query else '')
            return self.send(b'', 'text/plain', status=302, headers={'Location':target})
        if path in ('/', '/react/', '/react/index.html') or re.fullmatch(r'/react/assets/[A-Za-z0-9_-]+\.(js|css|woff2|jpg|jpeg|png)', path):
            relative = 'index.html' if path in ('/', '/react/', '/react/index.html') else path.removeprefix('/react/')
            root = REACT_DIST.absolute()
            asset = root / relative
            if root.resolve() != root or asset.resolve() != asset or not asset.is_file():
                raise LookupError('Сборка нового интерфейса недоступна')
            if asset.stat().st_size > 2_000_000:
                raise ValueError('Файл интерфейса превышает допустимый размер')
            mime = {'.html':'text/html','.js':'application/javascript','.css':'text/css','.woff2':'font/woff2','.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png'}[asset.suffix]
            charset = '; charset=utf-8' if asset.suffix in ('.html','.js','.css') else ''
            return self.send(asset.read_bytes(), mime+charset)
        if path in ("/legacy/", "/legacy/index.html", "/app.js", "/styles.css", "/workspace-polish.css", "/brand.svg"):
            name = "index.html" if path in ("/legacy/", "/legacy/index.html") else path[1:]
            mime = {"index.html": "text/html", "app.js": "application/javascript", "styles.css": "text/css", "workspace-polish.css":"text/css", "brand.svg":"image/svg+xml"}[name]
            return self.send((STATIC / name).read_bytes(), mime + "; charset=utf-8")
        if path == "/fixture-site/":
            return self.send((ROOT / "app/web_static/demo_site.html").read_bytes(), "text/html; charset=utf-8",
                             csp="default-src 'self'; style-src 'unsafe-inline'; script-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if path in ("/fixture-site/about", "/demo-site/about"):
            return self.send('<meta charset="utf-8"><h1>DEMO</h1><p>Учебная локальная страница.</p>'.encode("utf-8"), "text/html; charset=utf-8")
        if path == "/api/state":
            from .publications import client_link_overview
            links=client_link_overview(self.workspace.store,self.workspace.demo_reader.public)
            companies=self.workspace.store.companies()
            for company in companies:company["client_links"]=links.get(company["id"],[])
            return self.send({"ok": True, "companies": companies, "jobs": self.workspace.store.jobs(),
                              "preferences": self.workspace.store.preferences(), "appearance":self.workspace.store.sales_settings()['style'], "interface_mode":self.workspace.store.interface_mode(), "statuses": CONTACT_STATUSES,
                              "presence": PRESENCE, "version": VERSION+" · Локальное рабочее пространство", "verification_methods": METHODS, "demo_templates": catalog(), "screenshot_storage": self.workspace.screenshots.summary(),
                              "google": self.workspace.google_status()})
        if path == '/api/sales':
            return self.send({'ok':True,**self.workspace.store.sales_state()})
        crm=re.fullmatch(r'/api/crm/operations/([a-f0-9]{32})',path)
        if crm:
            if request_url.query:raise ValueError('Чтение операции CRM не принимает параметры')
            return self.send({'ok':True,**self.workspace.store.crm_operation(crm[1])})
        if path == '/api/settings':
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)-{'operation_id'} or len(query.get('operation_id',[]))>1:raise ValueError('Неверные параметры настроек')
            return self.send({'ok':True,'settings':self.workspace.store.workspace_settings(query.get('operation_id',[None])[0])})
        if path == '/api/diagnostics':
            if request_url.query:raise ValueError('Диагностика не принимает параметры')
            return self.send({'ok':True,'report':self.workspace.store.diagnostic_report()})
        if path == '/api/parser':
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)-{'run_id'} or len(query.get('run_id',[]))>1:raise ValueError('Неверные параметры результатов поиска')
            return self.send({'ok':True,**self.workspace.store.parser_state(query.get('run_id',[None])[0])})
        if path == '/api/facts':
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)!={'company_id'} or len(query['company_id'])!=1 or not re.fullmatch(r'[1-9][0-9]*',query['company_id'][0]):raise ValueError('Укажите одну компанию')
            return self.send({'ok':True,**self.workspace.facts.state(int(query['company_id'][0]))})
        if re.fullmatch(r"/api/companies/\d+", path):
            cid=int(path.rsplit('/',1)[1])
            return self.send({"ok": True, "company": {**self.workspace.store.company(cid),'screenshot_storage':self.workspace.screenshots.summary(cid)}})
        external_demo=re.fullmatch(r'/api/companies/([1-9][0-9]*)/external-demo',path)
        if external_demo:
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)-{'operation_id'} or len(query.get('operation_id',[]))>1:raise ValueError('Неверные параметры внешнего демо')
            return self.send({'ok':True,'external_demo':self.workspace.store.external_demo(int(external_demo[1]),query.get('operation_id',[None])[0])})
        publication=re.fullmatch(r'/api/companies/([1-9][0-9]*)/publication',path)
        if publication:
            query=parse_qs(request_url.query,keep_blank_values=True)
            if set(query)-{'operation_id'} or len(query.get('operation_id',[]))>1:raise ValueError('Неверные параметры чтения доступа')
            result=self.workspace.store.publication(int(publication[1]),query.get('operation_id',[None])[0])
            return self.send({'ok':True,'publication':self.workspace.demo_reader.describe(result)})
        if path == "/api/health":
            return self.send({"ok": True, "service": "lead-hunter-platform", "time": now(), "mode": "local"})
        if re.fullmatch(r'/backups/lead-hunter-[a-f0-9]{32}\.zip', path):
            from .backups import LIMIT
            directory = (self.workspace.store.path.parent / 'backups').absolute()
            archive = directory / path.rsplit('/', 1)[1]
            if directory.resolve() != directory or archive.is_symlink() or archive.resolve() != archive:
                raise LookupError('Копия недоступна')
            if archive.stat().st_size > LIMIT:
                raise ValueError('Архив превышает лимит скачивания')
            return self.send(archive.read_bytes(), 'application/zip', headers={
                'Content-Disposition': 'attachment; filename="' + archive.name + '"'})
        if path == "/export.csv":
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            fields = ("name", "country", "city", "category", "phone", "website", "presence_label", "source", "is_demo", "source_note", "checked_sources", "status", "tags", "next_contact", "lifecycle", "source_website", "site_verification_status", "site_verification_url", "site_verification_note", "site_verified_at", "lead_score", "lead_priority", "lead_ruleset", "lead_measured_at", "lead_assessment_state", "lead_assessment_reason", "offer_direction", "offer_label", "offer_stage", "offer_reason", "offer_ruleset", "prospect_score", "prospect_ruleset", "prospect_measured_at")
            fields=(*fields,'address','email',*DOMAINS,'opening_hours')
            writer.writerow(fields)
            for company in self.workspace.store.companies():
                if company['lifecycle'] != 'active':
                    continue
                company['tags'] = ', '.join(company['tags'])
                verification=company.get('site_verification') or {}
                lead=company['lead_assessment']
                prospect=company.get('prospect_assessment') or {}
                company.update(prospect_score=prospect.get('score'),prospect_ruleset=prospect.get('ruleset',''),prospect_measured_at=prospect.get('measured_at',''))
                company.update(site_verification_status=('demo_scenario' if company['is_demo'] else verification.get('status','unverified')),
                               site_verification_url=verification.get('url',''),site_verification_note=verification.get('evidence_note',''),
                               site_verified_at=verification.get('created_at',''),lead_score=lead['score'],lead_priority=lead['priority'],
                               lead_ruleset=lead['ruleset'],lead_measured_at=lead.get('measured_at',''),
                               lead_assessment_state=lead['state'],lead_assessment_reason='; '.join(lead['reasons']))
                company.update({f'offer_{key}':company['opportunity'][key] for key in ('direction','label','stage','reason','ruleset')})
                data=company.get('parser_data') or {};methods=contact_methods(company)
                company.update(email=data.get('email',''),opening_hours=data.get('opening_hours',''))
                company.update({k:'; '.join(m['url'] for m in methods if m['kind']==k) for k in DOMAINS})
                writer.writerow([csv_cell(company.get(k)) for k in fields])
            return self.send(("\ufeff" + output.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="lead-hunter-companies.csv"'})
        if path == '/export.xlsx':
            fields=['name','city','country','category','address','phone','website','email',*DOMAINS,'opening_hours','is_demo','source_note','status','next_contact','pipeline_stage','prospect_score','prospect_ruleset']
            rows=[]
            for c in self.workspace.store.companies():
                if c['lifecycle']!='active':continue
                data=c.get('parser_data') or {};methods=contact_methods(c)
                values={**c,'email':data.get('email',''),'opening_hours':data.get('opening_hours',''),
                    'pipeline_stage':c['pipeline']['stage'],'prospect_score':(c.get('prospect_assessment') or {}).get('score',''),
                    'prospect_ruleset':(c.get('prospect_assessment') or {}).get('ruleset','')}
                values.update({k:'; '.join(m['url'] for m in methods if m['kind']==k) for k in DOMAINS})
                rows.append([values.get(k,'') for k in fields])
            return self.send(xlsx_bytes(fields,rows),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="lead-hunter-companies.xlsx"'})
        if re.fullmatch(r"/screenshots/[a-f0-9]{32}-(desktop|mobile)\.png", path):
            return self.send(self.workspace.screenshots.read(path.rsplit('/',1)[1]), "image/png")
        if re.fullmatch(r'/demo-assets/(atelier|care|bistro)\.jpg',path):
            return self.send((Path(__file__).with_name('demo_assets')/path.rsplit('/',1)[1]).read_bytes(),'image/jpeg')
        if re.fullmatch(r'/demo-art/[a-z_]+\.svg',path):
            from .demo_families import FAMILIES,ART_FAMILY
            from .demo_artwork import industry_artwork
            key=path.rsplit('/',1)[1][:-4]
            if key not in FAMILIES:raise LookupError()
            svg=industry_artwork(ART_FAMILY.get(key,key)).replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" style="background:#19221f;color:'+FAMILIES[key][2]+'" ')
            svg=svg.replace('<g fill=', '<style>.art-solid{fill:currentColor;stroke:none}.art-wash{fill:currentColor;opacity:.15}</style><g fill=')
            return self.send(svg.encode(),'image/svg+xml',csp="default-src 'none'; style-src 'unsafe-inline'; sandbox")
        if path.startswith('/template-preview/'):
            return self.send(template_preview(path.rsplit('/',1)[1]).encode('utf-8'),'text/html; charset=utf-8',demo=True)
        if re.fullmatch(r'/demo-draft/[a-f0-9]{32}',path):
            return self.send(self.workspace.demo_preview_html(path.rsplit('/',1)[1]).encode('utf-8'),'text/html; charset=utf-8',demo=True)
        if re.fullmatch(r'/demo-export/[1-9][0-9]{0,8}',path):
            query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            values=query.get('version')
            if set(query)!={'version'} or not values or len(values)!=1 or not re.fullmatch(r'[1-9][0-9]{0,8}',values[0]):
                raise ValueError('Выберите одну сохранённую версию демо')
            version=int(values[0]);cid=int(path.rsplit('/',1)[1])
            return self.send(static_package(self.workspace.store,cid,version),'application/zip',headers={'Content-Disposition':f'attachment; filename="lead-hunter-demo-v{version}.zip"'})
        if re.fullmatch(r"/preview/\d+", path):
            query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
            values=query.get('version')
            if values is not None and (len(values)!=1 or not re.fullmatch(r'[1-9][0-9]{0,8}',values[0])):
                raise ValueError('Некорректный номер версии')
            version=int(values[0]) if values else None
            page=self.workspace.store.demo_html(int(path.rsplit('/',1)[1]),version)
            return self.send(page.encode('utf-8'),'text/html; charset=utf-8',demo=True)
        return self.error("Страница не найдена", 404)

    def do_POST(self):
        if not self.local_request() or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reject_post("Запрос с другого сайта отклонён", 403)
        try:
            if self.headers.get_content_type() != "application/json":
                return self.reject_post("Ожидается application/json", 415)
            length = int(self.headers.get("Content-Length", "0"))
            body_path=urlsplit(self.path).path
            limit=35_000_000 if body_path=='/api/portfolio' else 7_000_000 if body_path in ('/api/import','/api/import-preview') else 6_700_000 if body_path=='/api/demo-images/normalize' else 2_500_000 if re.fullmatch(r'/api/companies/[1-9][0-9]*/(demo|demo-preview)',body_path) else 1_000_000
            if not 0 < length <= limit:
                raise ValueError("Размер запроса должен быть от 1 до 1 000 000 байт")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Ожидается JSON-объект")
            path = urlsplit(self.path).path
            if path == '/api/outreach':return self.send(self.workspace.outreach.start(payload),status=202)
            outreach_control=re.fullmatch(r'/api/outreach/([a-f0-9]{32})/control',path)
            if outreach_control:return self.send(self.workspace.outreach.control(outreach_control[1],payload))
            if path == '/api/portfolio/from-demo':
                from .portfolio import from_demo
                return self.send(from_demo(self.workspace.store,payload))
            if path == '/api/portfolio/folders':
                from .portfolio import create_folder
                return self.send(create_folder(self.workspace.store,payload))
            if path == '/api/portfolio':
                from .portfolio import add
                return self.send(add(self.workspace.store,payload))
            rename_item=re.fullmatch(r'/api/portfolio/([a-f0-9]{32})/rename',path)
            rename_folder=re.fullmatch(r'/api/portfolio/folders/([a-z0-9]{1,32})/rename',path)
            rename_demo=re.fullmatch(r'/api/portfolio/demos/([1-9][0-9]{0,15})/rename',path)
            if rename_item or rename_folder or rename_demo:
                from .portfolio import rename
                kind,ident=('folder',rename_folder[1]) if rename_folder else ('demo',int(rename_demo[1])) if rename_demo else ('file',rename_item[1])
                return self.send(rename(self.workspace.store,kind,ident,payload))
            folder_archive=re.fullmatch(r'/api/portfolio/folders/([a-z0-9]{1,32})/archive',path)
            if folder_archive:
                from .portfolio import archive_folder
                return self.send(archive_folder(self.workspace.store,folder_archive[1],payload))
            demo_archive=re.fullmatch(r'/api/portfolio/demos/([1-9][0-9]{0,15})/archive',path)
            if demo_archive:
                from .portfolio import archive_demo
                return self.send(archive_demo(self.workspace.store,int(demo_archive[1]),payload))
            portfolio_archive=re.fullmatch(r'/api/portfolio/([a-f0-9]{32})/archive',path)
            if portfolio_archive:
                from .portfolio import archive
                return self.send(archive(self.workspace.store,portfolio_archive[1],payload))
            if path == '/api/hosting/settings':
                from .hosted_demos import save_settings
                return self.send(save_settings(self.workspace.store,payload))
            hosted=re.fullmatch(r'/api/companies/([1-9][0-9]*)/hosted-demos(?:/([a-f0-9]{32})/revoke)?',path)
            if hosted:
                from .hosted_demos import publish,revoke
                if hosted[2]:
                    if payload!={'confirm':True}:raise ValueError('Подтвердите снятие доступа')
                    return self.send(revoke(self.workspace.store,int(hosted[1]),hosted[2]))
                return self.send(publish(self.workspace.store,int(hosted[1]),payload))
            if path == '/api/cloud-ai/key':
                from .cloud_messages import save_key
                return self.send(save_key(self.workspace.store,payload))
            if path == '/api/cloud-ai/template':
                from .cloud_messages import generate_message_template
                return self.send(generate_message_template(self.workspace.store,payload))
            if path == '/api/cloud-ai/check':
                if payload!={}:raise ValueError('Проверка соединения не принимает дополнительные поля')
                from .cloud_messages import check_connection
                return self.send(check_connection(self.workspace.store))
            if path == '/api/help/ask':
                from .cloud_messages import answer_help
                return self.send(answer_help(self.workspace.store,payload))
            review_refresh=re.fullmatch(r'/api/companies/([1-9][0-9]*)/map-reviews',path)
            if review_refresh:return self.send(self.workspace.review_refresh.start(int(review_refresh[1]),payload),status=202)
            local_message=re.fullmatch(r'/api/companies/([1-9][0-9]*)/cloud-message',path)
            if local_message:return self.send(self.workspace.cloud_messages.start(int(local_message[1]),payload),status=202)
            if path == '/api/system/reset':
                from .system_actions import reset
                return self.send(reset(self.workspace.store,payload))
            if path == '/api/experience':
                from .experience import save
                return self.send({'ok':True,'settings':save(self.workspace.store,payload)})
            if path == '/api/settings':
                if urlsplit(self.path).query:raise ValueError('Настройки принимают только JSON')
                operation=self.workspace.store.save_workspace_settings(payload)
                return self.send({'ok':True,'settings':self.workspace.store.workspace_settings(operation['operation_id']),'operation':operation})
            if path == '/api/parser/start':
                return self.send({'ok':True,**self.workspace.parser.start(payload)},status=202)
            if path == '/api/facts/start':
                return self.send({'ok':True,**self.workspace.facts.start(payload)},status=202)
            facts_cancel=re.fullmatch(r'/api/facts/([1-9][0-9]*)/cancel',path)
            if facts_cancel:
                if payload:raise ValueError('Остановка не принимает дополнительных полей')
                return self.send({'ok':True,**self.workspace.facts.cancel(int(facts_cancel[1]))})
            if path == '/api/parser/import':
                return self.send({'ok':True,**self.workspace.store.import_candidates(payload)})
            parser_continue=re.fullmatch(r'/api/parser/([a-f0-9]{32})/continue',path)
            parser_batch=re.fullmatch(r'/api/parser/([a-f0-9]{32})/next-batch',path)
            if parser_batch:
                return self.send({'ok':True,**self.workspace.parser.next_batch(parser_batch[1],payload)},status=202)
            parser_site=re.fullmatch(r'/api/parser/([a-f0-9]{32})/check-site',path)
            if parser_site:
                return self.send({'ok':True,**self.workspace.parser.check_site(parser_site[1],payload)},status=202)
            if parser_continue:
                return self.send({'ok':True,**self.workspace.parser.resume(parser_continue[1],payload)},status=202)
            parser_cancel=re.fullmatch(r'/api/parser/([a-f0-9]{32})/cancel',path)
            if parser_cancel:
                if payload:raise ValueError('Остановка не принимает дополнительные поля')
                return self.send({'ok':True,**self.workspace.parser.cancel(parser_cancel[1])})
            if path == '/api/parser/clear-history':
                with self.workspace.parser.lock:
                    changed=self.workspace.store.clear_parser_history(payload)
                return self.send({'ok':True,'changed':changed})
            history_clear=re.fullmatch(r'/api/companies/([1-9][0-9]*)/clear-history',path)
            if history_clear:
                cid=int(history_clear[1])
                changed=self.workspace.store.clear_company_history(cid,payload)
                return self.send({'ok':True,'changed':changed,'company':self.workspace.store.company(cid)})
            if path == '/api/parser/clear-cache':
                if payload!={'confirm':True}:raise ValueError('Подтвердите очистку кэша OSM')
                with self.workspace.store.connect() as db:
                    if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone():raise ValueError('Сначала остановите поиск')
                    db.execute('DELETE FROM parser_cache')
                return self.send({'ok':True})
            ai = re.fullmatch(r'/api/companies/([1-9][0-9]*)/ai-operations(?:/([a-f0-9]{32})/(run|cancel|interrupt|acknowledge))?', path)
            if ai:
                if urlsplit(self.path).query:
                    raise ValueError('Данные ИИ-операции передаются только в JSON')
                cid, operation_id, action = int(ai[1]), ai[2], ai[3]
                result = (self.workspace.ai.prepare(cid, payload) if operation_id is None
                          else self.workspace.ai.action(cid, operation_id, action, payload))
                return self.send({'ok': True, 'operation': result})
            external_demo=re.fullmatch(r'/api/companies/([1-9][0-9]*)/external-demo',path)
            if external_demo:
                if urlsplit(self.path).query:raise ValueError('Запись внешнего демо принимает только JSON')
                cid=int(external_demo[1]);operation=self.workspace.store.change_external_demo(cid,payload)
                return self.send({'ok':True,'external_demo':self.workspace.store.external_demo(cid,operation['operation_id']),'operation':operation})
            publication=re.fullmatch(r'/api/companies/([1-9][0-9]*)/publication',path)
            if publication:
                cid=int(publication[1])
                if urlsplit(self.path).query:raise ValueError('Параметры записи доступа передаются только в JSON')
                # Establish the local reader before committing an activation.
                if payload.get('action')=='activate':self.workspace.demo_reader.origin()
                operation=self.workspace.store.change_publication(cid,payload)
                result=self.workspace.demo_reader.describe(self.workspace.store.publication(cid,operation['operation_id']))
                return self.send({'ok':True,'publication':result,'operation':operation})
            if path == '/api/backups':
                return self.send({'ok': True, **self.workspace.backup(payload)})
            if path=='/api/demo-images/normalize':
                if payload.get('confirm_rights') is not True:raise ValueError('Подтвердите право использовать изображение в макете')
                if not self.workspace.image_upload_lock.acquire(blocking=False):raise ValueError('Дождитесь обработки предыдущего изображения')
                try:
                    from .demo_images import normalize_image
                    return self.send({'ok':True,**normalize_image(payload.get('data'),payload.get('role'))})
                finally:self.workspace.image_upload_lock.release()
            if path=='/api/screenshots/delete':
                return self.send({'ok':True,**self.workspace.delete_screenshots(payload)})
            match=re.fullmatch(r'/api/companies/([1-9][0-9]*)/screenshots/delete',path)
            if match:
                return self.send({'ok':True,**self.workspace.delete_screenshots(payload,int(match[1]))})
            match=re.fullmatch(r"/api/jobs/([1-9][0-9]*)/cancel",path)
            if match:
                return self.send({"ok":True,**self.workspace.cancel_analysis(int(match[1]))},status=202)
            if path == "/api/search":
                return self.send({"ok": True, **self.workspace.search(payload)})
            if path == "/api/import":
                return self.send({"ok": True, **self.workspace.import_records(payload)})
            if path == '/api/import-preview':
                records=self.workspace.prepare_records(payload)
                return self.send({'ok':True,'total':len(records),'sample':[{'name':c['name'],'city':c['city'],'contacts':len(contact_methods(c)),'is_demo':c['is_demo']} for c in records[:5]],'network_requested':False})
            if path == "/api/preferences":
                return self.send({"ok": True, "preferences": self.workspace.store.preferences(payload)})
            if path == '/api/sales/settings':
                return self.send({'ok':True,'settings':self.workspace.store.save_sales_settings(payload)})
            contacts=re.fullmatch(r'/api/companies/([1-9][0-9]*)/contacts',path)
            if contacts:
                cid=int(contacts[1]);result=self.workspace.store.save_contacts(cid,payload)
                return self.send({'ok':True,**result,'company':self.workspace.store.company(cid)})
            sales=re.fullmatch(r'/api/companies/([1-9][0-9]*)/(pipeline|open-chat)',path)
            if sales:
                cid=int(sales[1])
                result=(self.workspace.store.move_pipeline(cid,payload) if sales[2]=='pipeline' else self.workspace.store.chat_link(cid,payload))
                return self.send({'ok':True,**result})
            if path == '/api/companies/bulk':
                count = self.workspace.store.move_companies(payload.get('ids'), payload.get('action'))
                return self.send({'ok':True, 'changed':count})
            if path == '/api/crm/bulk':
                return self.send({'ok':True,**self.workspace.store.bulk_crm(payload)})
            match = re.fullmatch(r"/api/companies/(\d+)/(contact|draft|demo|demo-preview|demo-design-prompt|demo-ai-prompt|demo-master-prompt|demo-ai-response|demo-restore|analyze|metadata|verify-site)", path)
            if not match:
                return self.error("Метод не найден", 404)
            company_id, action = int(match[1]), match[2]
            company = self.workspace.store.company(company_id)
            if action == 'demo-master-prompt':
                from .demo_wizard import build_master_prompt
                return self.send({'ok':True,**build_master_prompt(self.workspace.store,company,payload)})
            if action == 'demo-ai-prompt':
                return self.send({'ok':True,**wizard_prompt(company,payload)})
            elif action == 'demo-ai-response':
                return self.send({'ok':True,**wizard_response(payload)})
            elif action == 'verify-site':
                self.workspace.store.verify_site(company_id,payload)
            elif action == 'metadata':
                self.workspace.store.save_tags(company_id,payload.get('tags'))
            elif action == "contact":
                self.workspace.store.contact(company_id, payload)
            elif action == "draft":
                revision = payload.get('expected_revision')
                if set(payload) - {'body', 'expected_revision'} or type(revision) is not int or not 0 <= revision < 9007199254740991:
                    raise ValueError('Передайте исходную ревизию черновика. Обновите редактор перед сохранением.')
                body = payload.get("body")
                if 'body' not in payload:
                    body = draft_message(company, self.workspace.store.preferences()["service"])
                self.workspace.store.save_draft(company_id, body, revision)
            elif action == 'demo-design-prompt':
                allowed = {'title', 'description', 'about', 'eyebrow', 'services', 'design_brief'}
                if set(payload) - allowed:
                    raise ValueError('В задание передаются только бриф и тексты демо')
                config = validate_config(payload.get('title', company['name']), payload.get('description', ''), payload, incomplete=True)
                return self.send({'ok': True, **build_site_prompt(company, config)})
            elif action == 'demo-preview':
                return self.send({'ok':True,'preview_url':self.workspace.demo_preview(company,payload)})
            elif action == 'demo-restore':
                self.workspace.store.restore_demo(company_id,payload.get('version'),payload.get('base_version'))
            elif action == "demo":
                self.workspace.store.save_demo(company_id, payload.get("title", company["name"]), payload.get("description", ""),payload,payload.get('base_version'))
            else:
                result=(self.workspace.analyze_fixture(company_id) if company["is_demo"] and payload.get("scope")!="external_url"
                        else self.workspace.analyze_external(company_id,payload))
                return self.send({"ok": True, **result}, status=202)
            return self.send({"ok": True, "company": self.workspace.store.company(company_id)})
        except (PublicationConflict, DraftConflict, AIOperationConflict, SalesConflict) as exc:
            self.error(str(exc),409)
        except RateLimited as exc:
            self.send({'ok':False,'error':str(exc),'retry_after':exc.seconds},status=429)
        except AILimitReached as exc:
            self.error(str(exc),429)
        except (ValueError, UnicodeDecodeError) as exc:
            self.error(str(exc))
        except LookupError as exc:
            self.error(str(exc), 404)
        except Exception:
            logger.exception("Workspace write failed")
            self.error("Не удалось сохранить изменения. Подробности в локальном журнале.", 500)


def create_server(path, port=0, *, google_access=None, desktop_token=None):
    if desktop_token is not None and (not isinstance(desktop_token,str) or not re.fullmatch('[a-f0-9]{64}',desktop_token)):
        raise ValueError('Неверная сессия настольного приложения')
    server = create_local_server(Handler, port)
    server.desktop_token=desktop_token
    server.workspace = Workspace(path, google_access)
    server.workspace.base_url = f"http://127.0.0.1:{server.server_port}"
    return server
