"""Revisioned local demo links. This module does not deploy anything publicly."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from .local_server import create_local_server


TOKEN=re.compile(r'[a-f0-9]{48}')
OPERATION=re.compile(r'[a-f0-9]{32}')
SCHEMA='''
CREATE TABLE IF NOT EXISTS demo_publications (
 token TEXT PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
 version INTEGER, state TEXT NOT NULL CHECK(state IN ('active','revoked','deleted')),
 expires_at TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 FOREIGN KEY(company_id,version) REFERENCES demo_versions(company_id,version));
CREATE UNIQUE INDEX IF NOT EXISTS one_active_demo_link ON demo_publications(company_id) WHERE state='active';
CREATE TABLE IF NOT EXISTS publication_heads (
 company_id INTEGER PRIMARY KEY REFERENCES companies(id), revision INTEGER NOT NULL,
 current_token TEXT REFERENCES demo_publications(token));
CREATE TABLE IF NOT EXISTS publication_operations (
 operation_id TEXT PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
 payload_hash TEXT NOT NULL, applied_revision INTEGER NOT NULL, created_at TEXT NOT NULL);
'''

def utc_now():return datetime.now(timezone.utc)
def stamp(value):return value.isoformat(timespec='seconds')
def positive(value):return type(value) is int and 0<value<=9007199254740991

class PublicationConflict(ValueError):pass

def effective(row,at):
    state=row['state']
    return 'expired' if state=='active' and datetime.fromisoformat(row['expires_at'])<=at else state

class PublicationStore:
    def publication(self,company_id,operation_id=None):
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM companies WHERE id=?',(company_id,)).fetchone():raise LookupError('Компания не найдена')
            head=db.execute('SELECT * FROM publication_heads WHERE company_id=?',(company_id,)).fetchone()
            rows=db.execute('SELECT * FROM demo_publications WHERE company_id=? ORDER BY rowid DESC LIMIT 10',(company_id,)).fetchall()
            at=utc_now()
            summaries=[{k:r[k] for k in ('token','version','created_at','updated_at','expires_at')} | {'state':effective(r,at)} for r in rows]
            current=next((r for r in summaries if head and r['token']==head['current_token']),None)
            operation=None
            if operation_id is not None:
                if not OPERATION.fullmatch(operation_id):raise ValueError('Неверный ключ операции')
                row=db.execute('SELECT applied_revision FROM publication_operations WHERE operation_id=? AND company_id=?',(operation_id,company_id)).fetchone()
                if row:operation={'operation_id':operation_id,'applied_revision':row['applied_revision']}
            return {'company_id':company_id,'revision':head['revision'] if head else 0,'current':current,'history':summaries,'operation':operation,'mode':'local_only','checked_at':stamp(at)}

    def change_publication(self,company_id,payload):
        if set(payload)-{'action','expected_revision','operation_id','confirm','version','hours'}:raise ValueError('Неподдерживаемые поля доступа')
        action=payload.get('action');revision=payload.get('expected_revision');key=payload.get('operation_id')
        if action not in ('activate','revoke','delete'):raise ValueError('Выберите действие доступа')
        if type(revision) is not int or not 0<=revision<=9007199254740991:raise ValueError('Неверная ревизия доступа')
        if not isinstance(key,str) or not OPERATION.fullmatch(key):raise ValueError('Неверный ключ операции')
        if payload.get('confirm') is not True:raise ValueError('Подтвердите действие доступа')
        version=payload.get('version');hours=payload.get('hours')
        if action=='activate' and (not positive(version) or type(hours) is not int or not 1<=hours<=720):raise ValueError('Выберите сохранённую версию и срок 1..720 часов')
        canonical={k:payload.get(k) for k in ('action','expected_revision','confirm','version','hours')}
        fingerprint=hashlib.sha256(json.dumps(canonical,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM companies WHERE id=?',(company_id,)).fetchone():raise LookupError('Компания не найдена')
            previous=db.execute('SELECT * FROM publication_operations WHERE operation_id=?',(key,)).fetchone()
            if previous:
                if previous['company_id']!=company_id or previous['payload_hash']!=fingerprint:raise PublicationConflict('Ключ операции уже использован с другими данными')
                return {'operation_id':key,'applied_revision':previous['applied_revision'],'replayed':True}
            head=db.execute('SELECT * FROM publication_heads WHERE company_id=?',(company_id,)).fetchone()
            current_revision=head['revision'] if head else 0
            if revision!=current_revision:raise PublicationConflict('Доступ изменился в другом окне. Прочитайте актуальное состояние и подтвердите действие заново.')
            at=utc_now();timestamp=stamp(at);token=head['current_token'] if head else None
            if action=='activate':
                row=db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?',(company_id,)).fetchone()
                if row and row['lifecycle']!='active':raise ValueError('Сначала верните компанию в работу')
                if not db.execute('SELECT 1 FROM demo_versions WHERE company_id=? AND version=?',(company_id,version)).fetchone():raise LookupError('Сохранённая версия не найдена')
                db.execute("UPDATE demo_publications SET state='revoked',updated_at=? WHERE company_id=? AND state='active'",(timestamp,company_id))
                token=secrets.token_hex(24)
                db.execute('INSERT INTO demo_publications VALUES (?,?,?,?,?,?,?)',(token,company_id,version,'active',stamp(at+timedelta(hours=hours)),timestamp,timestamp))
            elif action=='revoke':
                if not token:raise ValueError('Ссылка ещё не создавалась')
                db.execute("UPDATE demo_publications SET state='revoked',updated_at=? WHERE token=? AND state!='deleted'",(timestamp,token))
            else:
                if not token:raise ValueError('Нет ссылок для удаления')
                db.execute("UPDATE demo_publications SET state='deleted',version=NULL,updated_at=? WHERE company_id=?",(timestamp,company_id))
            current_revision+=1
            db.execute('INSERT INTO publication_heads VALUES (?,?,?) ON CONFLICT(company_id) DO UPDATE SET revision=excluded.revision,current_token=excluded.current_token',(company_id,current_revision,token))
            db.execute('INSERT INTO publication_operations VALUES (?,?,?,?,?)',(key,company_id,fingerprint,current_revision,timestamp))
            return {'operation_id':key,'applied_revision':current_revision,'replayed':False}

    @staticmethod
    def revoke_company_links(db,company_id,timestamp):
        changed=db.execute("UPDATE demo_publications SET state='revoked',updated_at=? WHERE company_id=? AND state='active'",(timestamp,company_id)).rowcount
        if changed:db.execute('UPDATE publication_heads SET revision=revision+1 WHERE company_id=?',(company_id,))


def client_link_overview(store,server_mode):
    """Summarize public access for the workspace without exposing link capabilities."""
    found={}
    at=utc_now()
    with store.connect() as db:
        if server_mode:
            rows=db.execute("""SELECT p.company_id,p.version,p.state,p.expires_at FROM publication_heads h
                JOIN demo_publications p ON p.token=h.current_token
                WHERE p.state!='deleted'""")
            for row in rows:
                found[row['company_id']]=[{'version':row['version'],'state':effective(row,at),
                    'expires_at':row['expires_at']}]
        else:
            rows=db.execute("""SELECT company_id,version,status,expires_at FROM hosted_demo_operations
                WHERE status IN ('published','revoked') AND expires_at!=''
                ORDER BY expires_at DESC,rowid DESC""")
            for row in rows:
                try:
                    deadline=datetime.fromisoformat(row['expires_at'])
                    status=('active' if deadline>at else 'expired') if row['status']=='published' else 'revoked'
                except (TypeError,ValueError):
                    continue
                items=found.setdefault(row['company_id'],[])
                if status=='active' or not items:
                    items.append({'version':row['version'],'state':status,'expires_at':row['expires_at']})
            for cid,items in found.items():
                active=[item for item in items if item['state']=='active']
                if active:found[cid]=active
    return found


class DemoReader:
    """Lazy loopback-only listener. Fixed read-only SQL, no workspace routes."""
    public=False
    def __init__(self,path):self.path=path;self.lock=threading.Lock();self.server=None;self.thread=None;self.closed=False
    def origin(self):
        with self.lock:
            if self.closed:raise RuntimeError('Просмотр демо остановлен')
            if self.server is None:
                server=create_local_server(ReaderHandler);server.database=self.path
                thread=threading.Thread(target=server.serve_forever,name='local-demo-reader',daemon=True)
                try:thread.start()
                except BaseException:server.server_close();raise
                self.server=server;self.thread=thread
            return f'http://127.0.0.1:{self.server.server_port}'
    def describe(self,result):
        current=result['current'];origin=self.origin() if current and current['state']=='active' else None
        return {**result,'reader_origin':origin,'url':origin+'/d/'+current['token'] if origin else None}
    def close(self):
        with self.lock:
            self.closed=True
            if self.server:self.server.shutdown();self.server.server_close();self.thread.join(timeout=5)


def read_demo(path,token):
    # Never instantiate Store here: its startup migrations and job recovery write.
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as db:
        db.row_factory=sqlite3.Row
        row=db.execute('''SELECT p.state,p.expires_at,v.html,COALESCE(w.lifecycle,'active') AS lifecycle
          FROM demo_publications p LEFT JOIN demo_versions v ON v.company_id=p.company_id AND v.version=p.version
          LEFT JOIN company_workspace w ON w.company_id=p.company_id WHERE p.token=?''',(token,)).fetchone()
        if row is None:return 404,None
        if effective(row,utc_now())!='active' or row['lifecycle']!='active' or row['html'] is None:return 410,None
        return 200,row['html']


class ReaderHandler(BaseHTTPRequestHandler):
    server_version='LeadHunterDemo';sys_version=''
    def log_message(self,*args):pass  # Bearer link and headers must not enter logs.
    def respond(self,status,body,head=False):
        try:self.respond_body(status,body,head)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):self.close_connection=True
    def respond_body(self,status,body,head=False):
        content=body.encode('utf-8');self.send_response(status)
        for key,value in {'Content-Type':'text/html; charset=utf-8','Content-Length':str(len(content)),
          'Cache-Control':'no-store, max-age=0','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
          'X-Robots-Tag':'noindex, nofollow, noarchive','Cross-Origin-Resource-Policy':'same-origin',
          'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
          'Content-Security-Policy':"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; sandbox"}.items():self.send_header(key,value)
        self.end_headers()
        if not head:self.wfile.write(content)
    def get(self,head=False):
        if len(self.headers.get_all('Host',[]))!=1 or self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'):
            return self.respond(403,'<meta charset="utf-8"><h1>Адрес недоступен</h1>',head)
        request=urlsplit(self.path);match=re.fullmatch(r'/d/([a-f0-9]{48})',request.path)
        status,page=(404,None)
        if match and not request.query and not request.scheme and not request.netloc:
            try:status,page=read_demo(self.server.database,match[1])
            except (sqlite3.Error,ValueError,OSError):status=503
        messages={404:'Страница не найдена',410:'Демо больше недоступно',503:'Демо временно недоступно'}
        self.respond(status,page if status==200 else '<meta charset="utf-8"><h1>'+messages[status]+'</h1>',head)
    def do_GET(self):self.get()
    def do_HEAD(self):self.get(True)
    def do_POST(self):self.close_connection=True;self.respond(405,'<meta charset="utf-8"><h1>Только просмотр</h1>')
    do_PUT=do_POST
    do_PATCH=do_POST
    do_DELETE=do_POST
    do_OPTIONS=do_POST
