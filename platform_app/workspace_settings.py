"""Revisioned settings over shared preferences. No network or duplicate profile."""
import hashlib
import json
import re
import sqlite3
from .version import VERSION
from .domain import text
from .gis_secret import seal, reveal
from .parser_workspace import SERVERS
from .sales_workspace import STYLE_DEFAULTS,TEMPLATES,SalesConflict,operation_id,stamp

SEARCH_DEFAULTS={'server':'vk','fallback':True,'radius':1500,'per_pair':20,'total_limit':1000}
PROFILE_DEFAULTS={'service':'Разработка сайтов','monthly_budget':3000,'theme':'light'}
SCHEMA='''CREATE TABLE IF NOT EXISTS settings_operations (
 operation_id TEXT PRIMARY KEY, section TEXT NOT NULL, payload_hash TEXT NOT NULL,
 result TEXT NOT NULL, created_at TEXT NOT NULL);'''

def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def read(db,key,default):
    row=db.execute('SELECT payload FROM preferences WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else json.loads(json.dumps(default))
def write(db,key,value):db.execute('INSERT INTO preferences VALUES (?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload',(key,json.dumps(value,ensure_ascii=False)))
def parts(db):
    profile=read(db,'profile',PROFILE_DEFAULTS)
    sales=read(db,'sales',{'revision':0,'sender_name':'','clock':False,'templates':TEMPLATES,'style':STYLE_DEFAULTS,'themes':[]})
    extra=read(db,'workspace',{})
    return profile,sales,extra
def search_values(value):
    if not isinstance(value,dict) or set(value)!=set(SEARCH_DEFAULTS):raise ValueError('Проверьте параметры поиска')
    if not isinstance(value['server'],str) or value['server'] not in SERVERS or type(value['fallback']) is not bool:raise ValueError('Выберите сервер OSM и режим резерва')
    for key,lo,hi in [('radius',500,20000),('total_limit',1,5000)]:
        if type(value[key]) is not int or not lo<=value[key]<=hi:raise ValueError('Параметр поиска вне диапазона: '+key)
    if type(value['per_pair']) is not int or value['per_pair'] not in (20,50,100,200):raise ValueError('Выберите объём 20, 50, 100 или 200 на пару')
    return value.copy()
def sections(db):
    profile,sales,extra=parts(db)
    mode=extra.get('theme_mode',profile['theme']);override=sales.get('style',STYLE_DEFAULTS).get('theme','inherit')
    if mode not in ('light','dark','system') or override not in ('inherit','light','dark'):raise ValueError('Сохранённая тема не поддерживается')
    sender={'sender_name':sales['sender_name']}
    interface={'theme_mode':override if override!='inherit' else mode,'style_override':override!='inherit'}
    defaults=search_values({**SEARCH_DEFAULTS,**extra.get('search',{})})
    gis=read(db,'gis_credentials',{})
    return {'profile':{**sender,'revision':digest(sender)},'interface':{**interface,'revision':digest([interface,mode,profile['theme']])},'search':{**defaults,'revision':digest(defaults)},'gis':{'configured':bool(gis.get('key')),'revision':digest(gis)}}
def cache_snapshot(db):
    rows=[dict(r) for r in db.execute('SELECT key,fetched_at,expires_at,length(payload) AS bytes FROM parser_cache ORDER BY key')]
    return {'entries':len(rows),'bytes':sum(r['bytes'] for r in rows),'revision':digest(rows)}


class WorkspaceSettingsStore:
    def gis_key(self):
        with self.connect() as db:
            value=read(db,'gis_credentials',{}).get('key')
        return reveal(value) if value else ''
    def interface_mode(self):
        with self.connect() as db:
            profile,_,extra=parts(db)
            return extra.get('theme_mode',profile['theme'])

    def search_defaults(self):
        with self.connect() as db:return sections(db)['search']

    def workspace_settings(self,key=None):
        if key is not None:operation_id(key)
        with self.connect() as db:
            db.execute('BEGIN');value=sections(db)
            active=bool(db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone())
            row=db.execute('SELECT section,result FROM settings_operations WHERE operation_id=?',(key,)).fetchone() if key else None
            latest=db.execute("SELECT status,updated_at FROM parser_runs ORDER BY rowid DESC LIMIT 1").fetchone()
            return {**value,'cache':cache_snapshot(db),'search_active':active,
                'servers':[{'id':k,'name':v['name'],'terms':v['terms']} for k,v in SERVERS.items()],
                'last_search':dict(latest) if latest else None,
                'operation':({'operation_id':key,'section':row['section'],**json.loads(row['result'])} if row else None)}

    def save_workspace_settings(self,payload):
        if not isinstance(payload,dict) or set(payload)!={'section','revision','operation_id','values'}:raise ValueError('Неверные поля настроек')
        section=payload['section'];revision=payload['revision'];key=operation_id(payload['operation_id']);values=payload['values']
        if section not in ('profile','interface','search','cache','gis') or not isinstance(revision,str) or not re.fullmatch('[a-f0-9]{64}',revision):raise ValueError('Проверьте раздел и исходную ревизию')
        if not isinstance(values,dict):raise ValueError('Параметры должны быть объектом')
        if section=='profile':
            if set(values)!={'sender_name'}:raise ValueError('Неверные поля профиля')
            normalized={'sender_name':text(values['sender_name'],'Ваше имя',80)}
        elif section=='interface':
            if set(values)!={'theme_mode'} or values['theme_mode'] not in ('system','light','dark'):raise ValueError('Выберите тему')
            normalized=values.copy()
        elif section=='search':normalized=search_values(values)
        elif section=='gis':
            if set(values)!={'key'} or not isinstance(values['key'],str) or len(values['key'])>256 or any(ord(c)<33 or ord(c)>126 for c in values['key']):raise ValueError('Ключ 2ГИС должен содержать до 256 печатных символов ASCII')
            normalized={'key':seal(values['key']) if values['key'] else ''}
        else:
            if set(values)!={'confirm'} or values['confirm'] is not True:raise ValueError('Подтвердите очистку кэша')
            normalized=values.copy()
        fingerprint=digest(payload)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT section,payload_hash,result FROM settings_operations WHERE operation_id=?',(key,)).fetchone()
            if previous:
                if previous['section']!=section or previous['payload_hash']!=fingerprint:raise SalesConflict('Ключ операции уже использован с другими настройками')
                return {'operation_id':key,'section':section,**json.loads(previous['result']),'replayed':True}
            current=cache_snapshot(db) if section=='cache' else sections(db)[section]
            if current['revision']!=revision:raise SalesConflict('Настройки изменились в другом окне. Ваш ввод сохранён; перечитайте актуальные значения.')
            profile,sales,extra=parts(db);removed=0
            if section=='profile':sales.update(normalized);sales['revision']+=1;write(db,'sales',sales)
            elif section=='interface':
                extra.update(normalized);write(db,'workspace',extra)
                if normalized['theme_mode']!='system':profile['theme']=normalized['theme_mode'];write(db,'profile',profile)
                sales['style']={**STYLE_DEFAULTS,**sales.get('style',{}),'theme':'inherit'};sales['revision']+=1;write(db,'sales',sales)
            elif section=='search':extra['search']=normalized;write(db,'workspace',extra)
            elif section=='gis':write(db,'gis_credentials',normalized)
            else:
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone():raise ValueError('Сначала остановите поиск')
                removed=db.execute('DELETE FROM parser_cache').rowcount
            result={'revision':(cache_snapshot(db) if section=='cache' else sections(db)[section])['revision']}
            if section=='cache':result['removed']=removed
            db.execute('INSERT INTO settings_operations VALUES (?,?,?,?,?)',(key,section,fingerprint,json.dumps(result),stamp()))
            return {'operation_id':key,'section':section,**result,'replayed':False}

    def diagnostic_report(self):
        """Allowlist only. No paths, payload contents, URLs, names or secrets."""
        with self.connect() as db:
            db.execute('BEGIN')
            try:ok=db.execute('PRAGMA quick_check(1)').fetchone()[0]=='ok'
            except sqlite3.Error:ok=False
            count=db.execute('SELECT count(*) FROM companies').fetchone()[0]
            jobs=db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running','stopping')").fetchone()[0]
            cache=cache_snapshot(db)
            settings=sections(db)
        return {'format':'lead-hunter-diagnostics','format_version':1,'created_at':stamp(),'version':VERSION,
            'mode':'local','database':{'engine':'SQLite','integrity':'ok' if ok else 'needs_attention','companies':count,'active_jobs':jobs},
            'search':{'source':'osm','server':settings['search']['server'],'cache_entries':cache['entries'],'network_checked':False},
            'interface':{'theme_mode':settings['interface']['theme_mode']},
            'features':{'manual_ai':True,'static_export':True,'external_address':True,'accounts':False,'automatic_updates':False},
            'external_requests':0}
