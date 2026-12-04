import json
import hashlib
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .domain import CONTACT_STATUSES, text
from .demo_templates import validate_config, snapshot_company, render_demo
from .demo_families import FAMILIES
from .site_brief import validate_brief
from .domain import classify
from .lead_assessment import assess, verification_fields
from .prospect_scoring import assess_prospect
from .opportunities import opportunity
from .screenshots import visible_analysis
from .publications import PublicationStore, SCHEMA as PUBLICATION_SCHEMA
from .external_demos import ExternalDemoStore, SCHEMA as EXTERNAL_DEMO_SCHEMA
from .workspace_settings import WorkspaceSettingsStore, SCHEMA as SETTINGS_SCHEMA
from .sales_workspace import SalesStore, SCHEMA as SALES_SCHEMA
from .parser_workspace import ParserStore, SCHEMA as PARSER_SCHEMA
from .contact_store import ContactStore, SCHEMA as CONTACT_SCHEMA, revision as contact_revision
from .contacts import contact_methods
from .crm_bulk import BulkCRMStore, SCHEMA as CRM_SCHEMA, revision_for


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DraftConflict(ValueError):
    """The caller edited an older draft; never overwrite a newer revision."""


class Store(PublicationStore, ExternalDemoStore, SalesStore, ParserStore, ContactStore, WorkspaceSettingsStore, BulkCRMStore):
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            # Publication tables are added after the base schema below.
            db.executescript("""
            CREATE TABLE IF NOT EXISTS companies (
              id INTEGER PRIMARY KEY, record_key TEXT NOT NULL UNIQUE,
              payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Не связывались',
              created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS interactions (
              id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
              status TEXT NOT NULL, note TEXT NOT NULL, next_contact TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS jobs (
              id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL,
              payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS drafts (
              company_id INTEGER PRIMARY KEY REFERENCES companies(id), body TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS demos (
              company_id INTEGER PRIMARY KEY REFERENCES companies(id), title TEXT NOT NULL,
              description TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS company_workspace (
              company_id INTEGER PRIMARY KEY REFERENCES companies(id),
              lifecycle TEXT NOT NULL DEFAULT 'active', tags TEXT NOT NULL DEFAULT '[]');
            CREATE INDEX IF NOT EXISTS interactions_company ON interactions(company_id,id DESC);
            CREATE TABLE IF NOT EXISTS source_attempts (
              id INTEGER PRIMARY KEY, source TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS site_analyses (
              id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
              job_id INTEGER NOT NULL REFERENCES jobs(id), payload TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS demo_versions (
              id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
              version INTEGER NOT NULL, payload TEXT NOT NULL, html TEXT NOT NULL,
              created_at TEXT NOT NULL, restored_from INTEGER,
              UNIQUE(company_id,version));
            CREATE TABLE IF NOT EXISTS site_verifications (
              id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
              status TEXT NOT NULL, url TEXT NOT NULL, method TEXT NOT NULL,
              evidence_note TEXT NOT NULL, source_url TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS verification_company ON site_verifications(company_id,id DESC);
            CREATE TABLE IF NOT EXISTS screenshot_deletions (filename TEXT PRIMARY KEY,deleted_at TEXT NOT NULL);
            """)
            if 'config' not in {r['name'] for r in db.execute('PRAGMA table_info(demos)')}:
                db.execute("ALTER TABLE demos ADD COLUMN config TEXT NOT NULL DEFAULT '{}'")
            if 'revision' not in {r['name'] for r in db.execute('PRAGMA table_info(drafts)')}:
                db.execute('ALTER TABLE drafts ADD COLUMN revision INTEGER NOT NULL DEFAULT 1')
            # Import each pre-versioning demo once, preserving its content and timestamp.
            db.executescript(PUBLICATION_SCHEMA)
            db.executescript(EXTERNAL_DEMO_SCHEMA)
            db.executescript(SALES_SCHEMA)
            db.executescript(PARSER_SCHEMA)
            db.executescript(CONTACT_SCHEMA)
            db.executescript(SETTINGS_SCHEMA)
            db.executescript(CRM_SCHEMA)
            db.execute("CREATE TABLE IF NOT EXISTS cleared_parser_runs(id TEXT PRIMARY KEY)")
            if 'history_hidden' not in {r[1] for r in db.execute('PRAGMA table_info(interactions)')}:
                db.execute("ALTER TABLE interactions ADD COLUMN history_hidden INTEGER NOT NULL DEFAULT 0")
            db.execute("CREATE INDEX IF NOT EXISTS companies_osm_source ON companies(json_extract(payload,'$.parser_source.url')) WHERE coalesce(json_extract(payload,'$.is_demo'),0)=0")
            db.execute("UPDATE parser_runs SET status='interrupted', error='Программа была закрыта до завершения поиска. Полученные результаты сохранены; автоматического продолжения нет.', updated_at=? WHERE status IN ('running','queued','stopping')", (now(),))
            for row in db.execute('SELECT d.*,c.payload FROM demos d JOIN companies c ON c.id=d.company_id WHERE NOT EXISTS(SELECT 1 FROM demo_versions v WHERE v.company_id=d.company_id)').fetchall():
                config=validate_config(row['title'],row['description'],{'template':'classic'})
                company=snapshot_company(json.loads(row['payload']))
                payload={'renderer_version':1,'config':config,'company':company}
                db.execute('INSERT INTO demo_versions(company_id,version,payload,html,created_at) VALUES (?,1,?,?,?)',
                           (row['company_id'],json.dumps(payload,ensure_ascii=False),render_demo(company,config),row['updated_at']))
                db.execute('UPDATE demos SET config=? WHERE company_id=?',(json.dumps(config,ensure_ascii=False),row['company_id']))
            db.execute("UPDATE jobs SET status='interrupted', updated_at=? WHERE status IN ('running','queued','stopping')", (now(),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def unpack(row):
        return {**json.loads(row["payload"]), "id": row["id"], "status": row["status"],
                "created_at": row["created_at"], "updated_at": row["updated_at"],
                **({"has_draft": bool(row["has_draft"]), "has_demo": bool(row["has_demo"])} if "has_draft" in row.keys() else {})}

    @staticmethod
    def version_summary(payload):
        for role in ('photo','logo'):
            key=role+'_data'
            if payload['config'].get(key):
                payload['config'][role+'_fingerprint']=hashlib.sha256(payload['config'].pop(key).encode()).hexdigest()
        for photo in payload['config'].get('gallery',[]):
            if photo.get('data'):photo['fingerprint']=hashlib.sha256(photo.pop('data').encode()).hexdigest()
        html=payload['config'].pop('custom_html','')
        if html:
            payload['config']['html_fingerprint']=hashlib.sha256(html.encode()).hexdigest()
        return payload

    @staticmethod
    def enrich(db, company):
        # Older cards and missing-field enrichment can contain only some of
        # these optional facts. Keep the DTO shape stable without writing it.
        data=company.get('parser_data')
        if isinstance(data,dict):company['parser_data']={**data,'contacts':data.get('contacts') if isinstance(data.get('contacts'),list) else [],'opening_hours':data.get('opening_hours') if isinstance(data.get('opening_hours'),str) else ''}
        metadata = db.execute("SELECT lifecycle,tags FROM company_workspace WHERE company_id=?", (company['id'],)).fetchone()
        latest = db.execute("SELECT id,next_contact FROM interactions WHERE company_id=? ORDER BY id DESC LIMIT 1", (company['id'],)).fetchone()
        company.update(lifecycle=metadata['lifecycle'] if metadata else 'active',
                       tags=json.loads(metadata['tags']) if metadata else [],
                       next_contact=latest['next_contact'] if latest else '')
        company['pipeline']=SalesStore.pipeline_of(db,company)
        company['crm_revision']=revision_for(company,latest['id'] if latest else 0)
        row=db.execute('SELECT * FROM site_verifications WHERE company_id=? ORDER BY id DESC LIMIT 1',(company['id'],)).fetchone()
        verification=dict(row) if row else None
        company['site_verification']=verification
        company['source_website']=company.get('website','')
        if verification and verification['status']=='confirmed' and not company.get('is_demo'):
            company['website']=verification['url']
            company['ownership_evidence']='Проверено вручную пользователем: '+verification['evidence_note']
            company.update(classify(company))
            company['presence_label']='Сайт подтверждён вручную'
        company['lead_assessment']=assess(company,verification)
        company['prospect_assessment']=assess_prospect(company)
        company['contact_methods']=contact_methods(company)
        company['contact_revision']=contact_revision(company)
        if company.get('analysis'):
            company['analysis']=visible_analysis(db,company['analysis'],Path(db.execute('PRAGMA database_list').fetchone()['file']).parent/'analysis/screenshots')
        company['opportunity']=opportunity(company)
        company['next_action']=company['opportunity']['next_action']
        company['next_reason']=company['opportunity']['next_reason']
        # Current workspace follows the sales process; historic audit results
        # remain readable through the legacy/API without driving these actions.
        stage=company['pipeline']['stage']
        if stage in ('Сделка','Отказ'):
            company['next_action']='Посмотреть историю'
        elif company.get('has_demo'):
            company['next_action']='Подготовить сообщение'
        elif any(c['kind']!='website' for c in company['contact_methods']):
            company['next_action']='Создать персональное демо'
        else:company['next_action']='Дополнить контакты'
        company['next_reason']='Выберите доступный контакт, уточните задачи компании и подготовьте предложение.'
        return company

    def company(self, company_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
            if row is None:
                raise LookupError("Компания не найдена")
            company = self.enrich(db, self.unpack(row))
            company["history"] = [dict(r) for r in db.execute("SELECT id,company_id,status,note,next_contact,created_at FROM interactions WHERE company_id=? AND history_hidden=0 ORDER BY id DESC", (company_id,))]
            company["draft"] = dict(r) if (r := db.execute("SELECT * FROM drafts WHERE company_id=?", (company_id,)).fetchone()) else None
            company["demo"] = dict(r) if (r := db.execute("SELECT * FROM demos WHERE company_id=?", (company_id,)).fetchone()) else None
            company['demo_versions']=[{**{k:r[k] for k in ('version','created_at','restored_from')},**self.version_summary(json.loads(r['payload']))}
                                      for r in db.execute('SELECT version,payload,created_at,restored_from FROM demo_versions WHERE company_id=? ORDER BY version DESC',(company_id,))]
            if company['demo']:
                company['demo'].update(json.loads(company['demo'].pop('config')))
                company['demo']['version']=company['demo_versions'][0]['version']
            company["analysis_history"] = [{"id":r["id"],"job_id":r["job_id"],"created_at":r["created_at"],"analysis":visible_analysis(db,json.loads(r["payload"]),self.path.parent/'analysis/screenshots')}
                                           for r in db.execute("SELECT * FROM site_analyses WHERE company_id=? ORDER BY id DESC LIMIT 20",(company_id,))]
            company['verification_history']=[dict(r) for r in db.execute('SELECT * FROM site_verifications WHERE company_id=? ORDER BY id DESC',(company_id,))]
            return company

    def verify_site(self, company_id, payload):
        action=payload.get('action','confirm')
        if action not in ('confirm','revoke'):
            raise ValueError('Выберите подтверждение или отмену')
        fields=verification_fields(payload) if action=='confirm' else None
        reason=text(payload.get('reason'),'Причина отмены',2000,True) if action=='revoke' else ''
        expected=payload.get('expected_revision')
        if type(expected) is not int or expected<0:
            raise ValueError('Обновите карточку перед изменением подтверждения')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT payload FROM companies WHERE id=?',(company_id,)).fetchone()
            if row is None:
                raise LookupError('Компания не найдена')
            if json.loads(row['payload']).get('is_demo'):
                raise ValueError('DEMO использует вымышленный сценарий; реальную связь сайта здесь не подтверждают')
            current=db.execute('SELECT * FROM site_verifications WHERE company_id=? ORDER BY id DESC LIMIT 1',(company_id,)).fetchone()
            if expected!=(current['id'] if current else 0):
                raise ValueError('Подтверждение изменилось в другом окне. Обновите карточку.')
            if action=='revoke':
                if current is None or current['status']!='confirmed':
                    raise ValueError('Действующего подтверждения нет')
                fields={k:current[k] for k in ('url','method','source_url')}
                fields['evidence_note']=reason
            db.execute('INSERT INTO site_verifications(company_id,status,url,method,evidence_note,source_url,created_at) VALUES (?,?,?,?,?,?,?)',
                       (company_id,'confirmed' if action=='confirm' else 'revoked',fields['url'],fields['method'],fields['evidence_note'],fields['source_url'],now()))
            db.execute('UPDATE companies SET updated_at=? WHERE id=?',(now(),company_id))

    def companies(self):
        with self.connect() as db:
            return [self.enrich(db, self.unpack(row)) for row in db.execute("SELECT c.*, EXISTS(SELECT 1 FROM drafts d WHERE d.company_id=c.id) AS has_draft, EXISTS(SELECT 1 FROM demos d WHERE d.company_id=c.id) AS has_demo FROM companies c ORDER BY id DESC")]

    def save_tags(self, company_id, tags):
        if not isinstance(tags, list) or len(tags) > 10:
            raise ValueError('Допустимо до 10 тегов')
        clean, seen = [], set()
        for value in tags:
            tag = unicodedata.normalize('NFC', text(value, 'Тег', 30, True))
            if any(unicodedata.category(c).startswith('C') for c in tag) or ',' in tag:
                raise ValueError('Тег не должен содержать запятые и управляющие символы')
            if tag.casefold() not in seen:
                clean.append(tag)
                seen.add(tag.casefold())
        with self.connect() as db:
            if not db.execute('SELECT id FROM companies WHERE id=?', (company_id,)).fetchone():
                raise LookupError('Компания не найдена')
            db.execute("INSERT INTO company_workspace(company_id,tags) VALUES (?,?) ON CONFLICT(company_id) DO UPDATE SET tags=excluded.tags", (company_id,json.dumps(clean,ensure_ascii=False)))
            db.execute('UPDATE companies SET updated_at=? WHERE id=?', (now(),company_id))

    def clear_company_history(self, company_id, payload):
        ids = payload.get('ids')
        if set(payload) != {'ids', 'confirm'} or payload['confirm'] is not True or not isinstance(ids, list) or not 1 <= len(ids) <= 10000 or any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError('Подтвердите очистку выбранных записей истории')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone():
                raise LookupError('Компания не найдена')
            count = 0
            for entry in set(ids):
                count += db.execute("UPDATE interactions SET note='',history_hidden=1 WHERE company_id=? AND id=? AND history_hidden=0", (company_id,entry)).rowcount
            if count: db.execute('UPDATE companies SET updated_at=? WHERE id=?', (now(),company_id))
        return count

    def clear_parser_history(self, payload):
        ids = payload.get('ids')
        if set(payload) != {'ids', 'confirm'} or payload['confirm'] is not True or not isinstance(ids,list) or not 1 <= len(ids) <= 1000 or any(not isinstance(i,str) or len(i)!=32 or any(c not in '0123456789abcdef' for c in i) for i in ids):
            raise ValueError('Подтвердите очистку выбранных запросов')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone():
                raise ValueError('Сначала остановите поиск и дождитесь его завершения')
            count = 0
            for rid in set(ids):
                run = db.execute('SELECT job_id FROM parser_runs WHERE id=?',(rid,)).fetchone()
                if not run: continue
                db.execute('INSERT OR IGNORE INTO cleared_parser_runs VALUES (?)',(rid,))
                for table in ('parser_imports','parser_candidates','parser_resumes'):
                    db.execute('DELETE FROM '+table+' WHERE run_id=?',(rid,))
                db.execute('DELETE FROM parser_runs WHERE id=?',(rid,))
                db.execute('DELETE FROM jobs WHERE id=?',(run['job_id'],))
                count += 1
        return count

    def move_companies(self, ids, action):
        target = {'archive':'archive', 'trash':'trash', 'restore':'active'}.get(action) if isinstance(action,str) else None
        if not target or not isinstance(ids,list) or not 1 <= len(ids) <= 100 or any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError('Выберите действие и от 1 до 100 компаний')
        ids = list(dict.fromkeys(ids))
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for company_id in ids:
                if not db.execute('SELECT id FROM companies WHERE id=?',(company_id,)).fetchone():
                    raise LookupError('Компания не найдена; изменения не сохранены')
            for company_id in ids:
                db.execute('INSERT INTO company_workspace(company_id,lifecycle) VALUES (?,?) ON CONFLICT(company_id) DO UPDATE SET lifecycle=excluded.lifecycle', (company_id,target))
                db.execute('UPDATE companies SET updated_at=? WHERE id=?',(now(),company_id))
                if target!='active':self.revoke_company_links(db,company_id,now())
        return len(ids)

    def import_companies(self, companies, title, kind="import"):
        count = {"new": 0, "existing": 0, "changed": 0}
        timestamp = now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for company in companies:
                old = db.execute("SELECT * FROM companies WHERE record_key=?", (company["record_key"],)).fetchone()
                payload = json.dumps(company, ensure_ascii=False, sort_keys=True)
                if old is None:
                    db.execute("INSERT INTO companies(record_key,payload,created_at,updated_at) VALUES (?,?,?,?)", (company["record_key"], payload, timestamp, timestamp))
                    count["new"] += 1
                else:
                    previous = json.loads(old["payload"])
                    # Re-imports may add source facts, but must not erase manual
                    # contact corrections, enrichment or their provenance.
                    incoming=company;company={**previous,**incoming}
                    for key in ('country','address','phone','website'):
                        if previous.get(key) and not incoming.get(key):company[key]=previous[key]
                    old_data=previous.get('parser_data') or {};new_data=incoming.get('parser_data') or {}
                    if old_data or new_data:
                        merged={**old_data,**{k:v for k,v in new_data.items() if v}}
                        for k in ('rating','reviews_count','ratings_count'):
                            if k in new_data and new_data[k] is not None:merged[k]=new_data[k]
                        if previous.get('contact_edit_revision'):
                            for key in ('contacts','email','phones'):
                                if key in old_data:merged[key]=old_data[key]
                            company['phone']=previous.get('phone','')
                        else:
                            merged['contacts']=list({(v['kind'],v['url']):v for v in [*(old_data.get('contacts') or []),*(new_data.get('contacts') or [])]}.values())[:40]
                        company['parser_data']=merged
                    # Preserve analysis results when an unchanged source record is imported again.
                    unchanged = all(previous.get(k) == v for k, v in company.items())
                    count["existing" if unchanged else "changed"] += 1
                    if not unchanged:
                        if "analysis" in previous:
                            company = {**company, "analysis": previous["analysis"]}
                        db.execute("UPDATE companies SET payload=?, updated_at=? WHERE id=?", (json.dumps(company, ensure_ascii=False, sort_keys=True), timestamp, old["id"]))
            details = {**count, "processed": len(companies), "network_requested": False, "cost": 0,
                       "events": ["Параметры проверены", "Записи классифицированы", "Изменения сохранены в SQLite"]}
            cursor = db.execute("INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)", (kind, title, "completed", json.dumps(details, ensure_ascii=False), timestamp, timestamp))
        return {"job_id": cursor.lastrowid, **details}

    def jobs(self):
        with self.connect() as db:
            return [{**dict(row), "details": visible_analysis(db,json.loads(row["payload"]),self.path.parent/'analysis/screenshots')} for row in db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 100")]

    def add_job(self, kind, title):
        with self.connect() as db:
            return db.execute("INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)", (kind, title, "queued", "{}", now(), now())).lastrowid

    def job(self,job_id):
        with self.connect() as db:
            row=db.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
            if row is None:raise LookupError('Задание не найдено')
            return {**dict(row),'details':json.loads(row['payload'])}

    def reserve_source_attempt(self, source, daily_limit=20, monthly_limit=100):
        """Reserve before a provider call; concurrent workers cannot overspend a quota.

        Attempts remain consumed on failure/crash. UTC periods and limits are server
        controlled. Synthetic and real attempts use separate source buckets.
        """
        timestamp = now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            day = db.execute("SELECT count(*) FROM source_attempts WHERE source=? AND created_at>=?",
                             (source, timestamp[:10])).fetchone()[0]
            month = db.execute("SELECT count(*) FROM source_attempts WHERE source=? AND created_at>=?",
                               (source, timestamp[:7])).fetchone()[0]
            if day >= daily_limit or month >= monthly_limit:
                raise ValueError(f"Локальный лимит Google исчерпан: {daily_limit} запусков в день и {monthly_limit} в месяц (UTC).")
            db.execute("INSERT INTO source_attempts(source,created_at) VALUES (?,?)", (source, timestamp))
        return {"day_used": day + 1, "month_used": month + 1,
                "daily_limit": daily_limit, "monthly_limit": monthly_limit, "period_timezone": "UTC"}

    def source_usage(self, source, daily_limit, monthly_limit):
        timestamp = now()
        with self.connect() as db:
            day = db.execute("SELECT count(*) FROM source_attempts WHERE source=? AND created_at>=?", (source, timestamp[:10])).fetchone()[0]
            month = db.execute("SELECT count(*) FROM source_attempts WHERE source=? AND created_at>=?", (source, timestamp[:7])).fetchone()[0]
        return {"day_used": day, "month_used": month, "daily_limit": daily_limit, "monthly_limit": monthly_limit,
                "day_remaining": max(0, daily_limit-day), "month_remaining": max(0, monthly_limit-month),
                "warning": month * 100 >= monthly_limit * 80 or day >= daily_limit,
                "period_timezone": "UTC"}

    def finish_job(self, job_id, status, details):
        with self.connect() as db:
            db.execute("UPDATE jobs SET status=?,payload=?,updated_at=? WHERE id=?", (status, json.dumps(details, ensure_ascii=False), now(), job_id))

    def save_analysis(self, company_id, analysis, job_id=None):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM companies WHERE id=?", (company_id,)).fetchone()
            if row is None:
                raise LookupError("Компания не найдена")
            payload = json.loads(row["payload"])
            if job_id is not None:
                db.execute("INSERT INTO site_analyses(company_id,job_id,payload,created_at) VALUES (?,?,?,?)",
                           (company_id,job_id,json.dumps(analysis,ensure_ascii=False),now()))
            if analysis.get('state')!='cancelled' and (analysis.get("state")!="failed" or "analysis" not in payload):
                payload["analysis"] = analysis
            db.execute("UPDATE companies SET payload=?,updated_at=? WHERE id=?", (json.dumps(payload, ensure_ascii=False, sort_keys=True), now(), company_id))

    def contact(self, company_id, payload):
        status = text(payload.get("status"), "Статус", 100, True)
        if status not in CONTACT_STATUSES:
            raise ValueError("Выберите допустимый статус")
        note = text(payload.get("note"), "Заметка", 4000)
        date = text(payload.get("next_contact"), "Дата", 20)
        if date:
            try:
                date = datetime.strptime(date, "%Y-%m-%d").strftime('%Y-%m-%d')
            except ValueError as exc:
                raise ValueError("Дата должна иметь формат ГГГГ-ММ-ДД") from exc
        with self.connect() as db:
            if not db.execute("SELECT id FROM companies WHERE id=?", (company_id,)).fetchone():
                raise LookupError("Компания не найдена")
            db.execute("UPDATE companies SET status=?,updated_at=? WHERE id=?", (status, now(), company_id))
            db.execute("INSERT INTO interactions(company_id,status,note,next_contact,created_at) VALUES (?,?,?,?,?)", (company_id, status, note, date, now()))

    def save_draft(self, company_id, body, expected_revision=None):
        # None is for trusted local callers/fixtures. HTTP requires a revision.
        if expected_revision is not None and (type(expected_revision) is not int or not 0 <= expected_revision < 9007199254740991):
            raise ValueError('Неверная ревизия черновика')
        body = text(body, "Сообщение", 6000, True)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM companies WHERE id=?', (company_id,)).fetchone():
                raise LookupError('Компания не найдена')
            row = db.execute('SELECT revision FROM drafts WHERE company_id=?', (company_id,)).fetchone()
            revision = row['revision'] if row else 0
            if expected_revision is not None and revision != expected_revision:
                raise DraftConflict('Черновик изменился в другом окне. Ввод оставлен. Прочитайте сохранённый текст перед новой записью; в прежнем редакторе сначала скопируйте свой текст и откройте карточку заново.')
            if revision >= 9007199254740991:
                raise ValueError('Достигнут предел ревизий черновика')
            db.execute('''INSERT INTO drafts(company_id,body,updated_at,revision) VALUES (?,?,?,?)
                          ON CONFLICT(company_id) DO UPDATE SET body=excluded.body,
                          updated_at=excluded.updated_at,revision=excluded.revision''',
                       (company_id, body, now(), revision + 1))
        return body

    @staticmethod
    def check_demo_revision(base_version, latest):
        if base_version is not None and (type(base_version) is not int or base_version!=latest):
            raise ValueError('Демо изменилось в другом окне. Скопируйте несохранённые правки и обновите страницу перед сохранением.')

    @staticmethod
    def insert_demo_version(db, company_id, version, payload, rendered, timestamp, restored_from=None):
        config=payload['config']
        db.execute('INSERT INTO demo_versions(company_id,version,payload,html,created_at,restored_from) VALUES (?,?,?,?,?,?)',
                   (company_id,version,json.dumps(payload,ensure_ascii=False),rendered,timestamp,restored_from))
        db.execute('INSERT INTO demos(company_id,title,description,updated_at,config) VALUES (?,?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET title=excluded.title,description=excluded.description,updated_at=excluded.updated_at,config=excluded.config',
                   (company_id,config['title'],config['description'],timestamp,json.dumps(config,ensure_ascii=False)))

    def save_demo(self, company_id, title, description, options=None, base_version=None):
        config=validate_config(title,description,options)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT payload FROM companies WHERE id=?',(company_id,)).fetchone()
            if row is None:
                raise LookupError('Компания не найдена')
            latest=db.execute('SELECT COALESCE(MAX(version),0) FROM demo_versions WHERE company_id=?',(company_id,)).fetchone()[0]
            self.check_demo_revision(base_version,latest)
            previous = db.execute('SELECT config FROM demos WHERE company_id=?', (company_id,)).fetchone()
            if previous:
                saved=json.loads(previous['config'])
                for key in ('design_brief','gallery','custom_html','content_mode','language','demo_theme','demo_accent'):
                    if key not in (options or {}) and key in saved:config[key]=saved[key]
                config=validate_config(title,description,config)
            company=snapshot_company(json.loads(row['payload']))
            payload={'renderer_version':6 if config['template'] in FAMILIES or config.get('gallery') else 3 if config.get('content_mode')=='html' or config.get('gallery') else 1 if config['template']=='classic' else 2,'config':config,'company':company}
            self.insert_demo_version(db,company_id,latest+1,payload,render_demo(company,config),now())
        return latest+1

    def demo_html(self, company_id, version=None):
        if version is not None and (type(version) is not int or version<1):
            raise ValueError('Номер версии должен быть положительным целым числом')
        with self.connect() as db:
            row=(db.execute('SELECT html FROM demo_versions WHERE company_id=? ORDER BY version DESC LIMIT 1',(company_id,)).fetchone()
                 if version is None else db.execute('SELECT html FROM demo_versions WHERE company_id=? AND version=?',(company_id,version)).fetchone())
            if row is None:
                raise LookupError('Версия демо не найдена')
            return row['html']

    def restore_demo(self, company_id, version, base_version=None):
        if type(version) is not int or version<1:
            raise ValueError('Выберите сохранённую версию')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT payload,html FROM demo_versions WHERE company_id=? AND version=?',(company_id,version)).fetchone()
            if row is None:
                raise LookupError('Версия демо не найдена')
            latest=db.execute('SELECT MAX(version) FROM demo_versions WHERE company_id=?',(company_id,)).fetchone()[0]
            self.check_demo_revision(base_version,latest)
            self.insert_demo_version(db,company_id,latest+1,json.loads(row['payload']),row['html'],now(),version)
        return latest+1

    def preferences(self, payload=None):
        defaults = {"service": "Разработка сайтов", "monthly_budget": 3000, "theme": "light"}
        with self.connect() as db:
            if payload is not None:
                service = text(payload.get("service"), "Услуга", 120, True)
                amount = payload.get("monthly_budget", 3000)
                if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= 3000:
                    raise ValueError("Бюджет должен быть целым числом от 0 до 3 000 ₽")
                theme = payload.get("theme", "light")
                if theme not in ("light", "dark"):
                    raise ValueError("Неизвестная тема")
                defaults.update(service=service, monthly_budget=amount, theme=theme)
                db.execute("INSERT INTO preferences VALUES ('profile',?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload", (json.dumps(defaults, ensure_ascii=False),))
            elif (row := db.execute("SELECT payload FROM preferences WHERE key='profile'").fetchone()):
                defaults.update(json.loads(row[0]))
        return defaults
