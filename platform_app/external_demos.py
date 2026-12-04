"""User-confirmed external static demo addresses. Never fetch or deploy a URL."""
import hashlib
import ipaddress
import json
import re
from urllib.parse import urlsplit, urlunsplit, unquote

from .publications import OPERATION, PublicationConflict, positive, stamp, utc_now

SCHEMA='''
CREATE TABLE IF NOT EXISTS external_demo_heads (
 company_id INTEGER PRIMARY KEY REFERENCES companies(id), revision INTEGER NOT NULL,
 url TEXT, version INTEGER, html_sha256 TEXT, confirmed_at TEXT,
 FOREIGN KEY(company_id,version) REFERENCES demo_versions(company_id,version));
CREATE TABLE IF NOT EXISTS external_demo_operations (
 operation_id TEXT PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id),
 payload_hash TEXT NOT NULL, applied_revision INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS external_demo_history (
 company_id INTEGER NOT NULL REFERENCES companies(id), revision INTEGER NOT NULL,
 action TEXT NOT NULL, url TEXT, version INTEGER, html_sha256 TEXT, confirmed_at TEXT NOT NULL,
 PRIMARY KEY(company_id,revision));
'''


def public_demo_url(value):
    if not isinstance(value,str) or not value or len(value)>2048:
        raise ValueError('Укажите публичный HTTPS-адрес демо')
    # Reject controls before URL parsers silently strip them, including escaped CR/LF.
    decoded=unquote(unquote(value))
    if any(c.isspace() or ord(c)<32 or ord(c)==127 for c in decoded) or '\\' in value:
        raise ValueError('В адресе демо недопустимы пробелы и управляющие символы')
    try:
        u=urlsplit(value)
        host=(u.hostname or '').encode('idna').decode('ascii').lower()
        if u.scheme!='https' or u.username is not None or u.password is not None or u.port is not None:
            raise ValueError
        if not host or len(host)>253 or host.endswith('.') or '.' not in host or not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+',host):
            raise ValueError
        if any(part.startswith('-') or part.endswith('-') or len(part)>63 for part in host.split('.')):
            raise ValueError
        if host.rsplit('.',1)[1] in {'local','localhost','internal','lan','home','test','invalid','example','onion','arpa'} or not re.search(r'[a-z]',host.rsplit('.',1)[1]):
            raise ValueError
        try:ipaddress.ip_address(host)
        except ValueError:pass
        else:raise ValueError
    except (ValueError,UnicodeError):
        raise ValueError('Нужен публичный HTTPS-адрес без порта, логина и локального IP') from None
    return urlunsplit(('https',host,u.path or '/',u.query,u.fragment))


class ExternalDemoStore:
    def external_demo(self,cid,operation_id=None):
        if operation_id is not None and (not isinstance(operation_id,str) or not OPERATION.fullmatch(operation_id)):
            raise ValueError('Неверный ключ операции внешнего демо')
        with self.connect() as db:
            db.execute('BEGIN')
            if not db.execute('SELECT 1 FROM companies WHERE id=?',(cid,)).fetchone():raise LookupError('Компания не найдена')
            row=db.execute('SELECT * FROM external_demo_heads WHERE company_id=?',(cid,)).fetchone()
            life=db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?',(cid,)).fetchone()
            current={k:row[k] for k in ('url','version','html_sha256','confirmed_at')} if row and row['url'] else None
            op=db.execute('SELECT operation_id,applied_revision FROM external_demo_operations WHERE company_id=? AND operation_id=?',(cid,operation_id)).fetchone() if operation_id else None
            history=[dict(r) for r in db.execute('SELECT revision,action,url,version,html_sha256,confirmed_at FROM external_demo_history WHERE company_id=? ORDER BY revision DESC LIMIT 10',(cid,))]
            latest=db.execute('SELECT MAX(version) FROM demo_versions WHERE company_id=?',(cid,)).fetchone()[0]
            return {'company_id':cid,'revision':row['revision'] if row else 0,'current':current,
                'available':bool(current and (not life or life['lifecycle']=='active')),
                'latest_version':latest or 0,'history':history,'operation':dict(op) if op else None}

    def change_external_demo(self,cid,payload):
        if not isinstance(payload,dict) or set(payload)-{'action','expected_revision','operation_id','confirm','url','version'}:
            raise ValueError('Неподдерживаемые поля внешнего демо')
        action=payload.get('action');revision=payload.get('expected_revision');key=payload.get('operation_id')
        if action not in ('set','remove') or type(revision) is not int or not 0<=revision<=9007199254740991:
            raise ValueError('Выберите действие и актуальную ревизию внешнего демо')
        if not isinstance(key,str) or not OPERATION.fullmatch(key):raise ValueError('Неверный ключ операции внешнего демо')
        if payload.get('confirm') is not True:raise ValueError('Подтвердите проверку внешней версии')
        if action=='set':
            if not positive(payload.get('version')):raise ValueError('Выберите сохранённую версию демо')
            url=public_demo_url(payload.get('url'));version=payload['version']
        else:
            if 'url' in payload or 'version' in payload:raise ValueError('Удаление записи не принимает адрес и версию')
            url=None;version=None
        fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM companies WHERE id=?',(cid,)).fetchone():raise LookupError('Компания не найдена')
            old=db.execute('SELECT * FROM external_demo_operations WHERE operation_id=?',(key,)).fetchone()
            if old:
                if old['company_id']!=cid or old['payload_hash']!=fingerprint:raise PublicationConflict('Ключ операции уже использован с другими данными')
                return {'operation_id':key,'applied_revision':old['applied_revision'],'replayed':True}
            head=db.execute('SELECT revision,url FROM external_demo_heads WHERE company_id=?',(cid,)).fetchone()
            if revision!=(head['revision'] if head else 0):raise PublicationConflict('Внешнее демо изменено в другом окне. Перечитайте состояние; ваш ввод сохранён.')
            digest=None
            if action=='set':
                life=db.execute('SELECT lifecycle FROM company_workspace WHERE company_id=?',(cid,)).fetchone()
                if life and life['lifecycle']!='active':raise ValueError('Сначала верните компанию в работу')
                saved=db.execute('SELECT html FROM demo_versions WHERE company_id=? AND version=?',(cid,version)).fetchone()
                if not saved:raise LookupError('Сохранённая версия не найдена')
                digest=hashlib.sha256(saved['html'].encode()).hexdigest()
            elif not head or not head['url']:raise ValueError('Внешний адрес ещё не записан')
            at=stamp(utc_now());revision+=1
            db.execute('INSERT INTO external_demo_heads VALUES (?,?,?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET revision=excluded.revision,url=excluded.url,version=excluded.version,html_sha256=excluded.html_sha256,confirmed_at=excluded.confirmed_at',(cid,revision,url,version,digest,at))
            db.execute('INSERT INTO external_demo_history VALUES (?,?,?,?,?,?,?)',(cid,revision,action,url,version,digest,at))
            db.execute('INSERT INTO external_demo_operations VALUES (?,?,?,?,?)',(key,cid,fingerprint,revision,at))
            return {'operation_id':key,'applied_revision':revision,'replayed':False}
