"""Atomic user-selected CRM changes with snapshot checks and durable replay."""
import hashlib
import json
import re
import unicodedata
from datetime import date

from .domain import text
from .sales_workspace import STAGES, SalesConflict, operation_id, stamp, SalesStore

SCHEMA='''CREATE TABLE IF NOT EXISTS crm_bulk_operations (
 operation_id TEXT PRIMARY KEY, request TEXT NOT NULL, result TEXT NOT NULL,
 created_at TEXT NOT NULL);'''


def revision_for(company,interaction_id):
    snapshot={key:company[key] for key in ('id','status','lifecycle','tags','next_contact','pipeline')}
    snapshot['interaction_id']=interaction_id
    return hashlib.sha256(json.dumps(snapshot,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def tags_for(values):
    if not isinstance(values,list) or len(values)>20:raise ValueError('Допустимо до 10 тегов')
    clean=[];seen=set()
    for value in values:
        tag=unicodedata.normalize('NFC',text(value,'Тег',30,True))
        if ',' in tag or any(unicodedata.category(c).startswith('C') for c in tag):raise ValueError('Тег не должен содержать запятые и управляющие символы')
        if tag.casefold() not in seen:clean.append(tag);seen.add(tag.casefold())
    if len(clean)>10:raise ValueError('У компании останется больше 10 тегов. Ничего не изменено.')
    return clean


def validate(payload):
    if not isinstance(payload,dict) or set(payload)!={'operation_id','items','changes'}:raise ValueError('Неверные поля пакетной операции')
    op=operation_id(payload['operation_id']);items=payload['items'];changes=payload['changes']
    if not isinstance(items,list) or not 1<=len(items)<=100:raise ValueError('Выберите от 1 до 100 компаний')
    for item in items:
        if not isinstance(item,dict) or set(item)!={'id','revision'} or type(item['id']) is not int or not 1<=item['id']<9007199254740991 or not isinstance(item['revision'],str) or not re.fullmatch('[a-f0-9]{64}',item['revision']):
            raise ValueError('Перечитайте CRM выбранных компаний')
    if len({i['id'] for i in items})!=len(items):raise ValueError('Выберите разные компании')
    if not isinstance(changes,dict) or not changes or set(changes)-{'stage','tags_add','tags_remove','next_contact'}:raise ValueError('Выберите допустимые изменения CRM')
    clean={}
    if 'stage' in changes:
        if not isinstance(changes['stage'],str) or changes['stage'] not in STAGES:raise ValueError('Выберите этап воронки')
        clean['stage']=changes['stage']
    for key in ('tags_add','tags_remove'):
        if key in changes:
            if not isinstance(changes[key],list) or len(changes[key])>10:raise ValueError('Допустимо до 10 тегов')
            clean[key]=tags_for(changes[key])
    if {t.casefold() for t in clean.get('tags_add',[])}&{t.casefold() for t in clean.get('tags_remove',[])}:raise ValueError('Один тег нельзя одновременно добавлять и удалять')
    if 'next_contact' in changes:
        value=changes['next_contact']
        if not isinstance(value,str) or value and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value)):
            raise ValueError('Дата должна иметь формат ГГГГ-ММ-ДД')
        if value:
            try:date.fromisoformat(value)
            except ValueError:raise ValueError('Проверьте дату следующего контакта') from None
        clean['next_contact']=value
    if not any(k in clean for k in ('stage','next_contact')) and not any(clean.values()):raise ValueError('Выберите хотя бы одно изменение')
    canonical=json.dumps({'items':sorted(items,key=lambda i:i['id']),'changes':clean},ensure_ascii=False,sort_keys=True)
    return op,items,clean,canonical


def snapshot(db,cid):
    row=db.execute('SELECT c.*,EXISTS(SELECT 1 FROM demos WHERE company_id=c.id) has_demo FROM companies c WHERE id=?',(cid,)).fetchone()
    if not row:raise SalesConflict('Часть компаний больше недоступна. Ничего не изменено; перечитайте выбор.')
    meta=db.execute('SELECT lifecycle,tags FROM company_workspace WHERE company_id=?',(cid,)).fetchone()
    latest=db.execute('SELECT id,next_contact FROM interactions WHERE company_id=? ORDER BY id DESC LIMIT 1',(cid,)).fetchone()
    c={'id':cid,'name':json.loads(row['payload']).get('name',''),'status':row['status'],
       'lifecycle':meta['lifecycle'] if meta else 'active','tags':json.loads(meta['tags']) if meta else [],
       'next_contact':latest['next_contact'] if latest else '', 'pipeline':SalesStore.pipeline_of(db,dict(row))}
    c['revision']=revision_for(c,latest['id'] if latest else 0)
    return c


class BulkCRMStore:
    def crm_operation(self,op):
        operation_id(op)
        with self.connect() as db:
            row=db.execute('SELECT result,created_at FROM crm_bulk_operations WHERE operation_id=?',(op,)).fetchone()
        return {'operation':{'operation_id':op,'created_at':row['created_at'],**json.loads(row['result'])} if row else None}

    def bulk_crm(self,payload):
        op,items,changes,canonical=validate(payload)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT request,result FROM crm_bulk_operations WHERE operation_id=?',(op,)).fetchone()
            if old:
                if old['request']!=canonical:raise SalesConflict('ID операции уже использован для другого изменения CRM')
                return {**json.loads(old['result']),'replayed':True}
            current=[snapshot(db,i['id']) for i in items]
            if any(c['lifecycle']!='active' or c['revision']!=i['revision'] for c,i in zip(current,items)):
                raise SalesConflict('CRM или состав выбранных компаний изменились. Ничего не сохранено; перечитайте выбор и проверьте изменения.')
            planned=[]
            for c in current:
                remove={t.casefold() for t in changes.get('tags_remove',[])}
                tags=tags_for([t for t in c['tags'] if t.casefold() not in remove]+changes.get('tags_add',[]))
                planned.append((c,tags))
            ts=stamp();results=[]
            for c,tags in planned:
                cid=c['id'];fields=[]
                if tags!=c['tags']:
                    db.execute('INSERT INTO company_workspace(company_id,tags) VALUES (?,?) ON CONFLICT(company_id) DO UPDATE SET tags=excluded.tags',(cid,json.dumps(tags,ensure_ascii=False)))
                    fields.append('tags')
                if 'stage' in changes and c['pipeline']['stage']!=changes['stage']:
                    rev=c['pipeline']['revision']
                    db.execute('INSERT INTO sales_pipeline VALUES (?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET stage=excluded.stage,revision=excluded.revision,updated_at=excluded.updated_at',(cid,changes['stage'],rev+1,ts))
                    event_id=hashlib.sha256(f'crm:{op}:{cid}'.encode()).hexdigest()[:32]
                    db.execute('INSERT INTO sales_events VALUES (?,?,?,?,?)',(event_id,cid,'stage',json.dumps({'stage':changes['stage'],'revision':rev},ensure_ascii=False),ts))
                    fields.append('stage')
                if 'next_contact' in changes and c['next_contact']!=changes['next_contact']:
                    db.execute('INSERT INTO interactions(company_id,status,note,next_contact,created_at) VALUES (?,?,?,?,?)',(cid,c['status'],'Пакетное изменение даты следующего контакта',changes['next_contact'],ts))
                    fields.append('next_contact')
                if fields:db.execute('UPDATE companies SET updated_at=? WHERE id=?',(ts,cid))
                results.append({'id':cid,'fields':fields,'revision':snapshot(db,cid)['revision']})
            result={'operation_id':op,'selected':len(items),'changed':sum(bool(r['fields']) for r in results),'results':results}
            db.execute('INSERT INTO crm_bulk_operations VALUES (?,?,?,?)',(op,canonical,json.dumps(result,ensure_ascii=False),ts))
        return {**result,'replayed':False}
