"""Explicit one-card review refresh. No broad matching, hidden API or CAPTCHA bypass."""
import json,re,threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from .sales_workspace import operation_id,stamp,SalesConflict
from . import gis_browser

class ReviewRefresh:
    def __init__(self,store):
        self.store=store;self.lock=threading.Lock();self.stop=threading.Event();self.closed=False;self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='map-review')
        with store.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS review_refresh_operations(id TEXT PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),job_id INTEGER,status TEXT NOT NULL,error TEXT NOT NULL,created_at TEXT NOT NULL)")
            db.execute("UPDATE review_refresh_operations SET status='interrupted',error='Приложение было закрыто. Старые данные сохранены.' WHERE status IN ('queued','running')")
    def read(self,cid):
        self.store.company(cid)
        with self.store.connect() as db:r=db.execute('SELECT id,status,error,created_at FROM review_refresh_operations WHERE company_id=? ORDER BY rowid DESC LIMIT 1',(cid,)).fetchone()
        return {'ok':True,'operation':dict(r) if r else None,'company':self.store.company(cid)}
    def start(self,cid,p):
        if set(p)!={'operation_id','confirm'} or p['confirm'] is not True:raise ValueError('Подтвердите запрос одной карточки карт')
        key=operation_id(p['operation_id']);c=self.store.company(cid);url=(c.get('parser_source') or {}).get('url','');parsed=urlsplit(url)
        match=re.fullmatch(r'/(?:(?P<slug>[^/]+)/)?firm/(?P<id>[1-9][0-9]{0,19})/?',parsed.path)
        if c.get('is_demo') or parsed.scheme!='https' or parsed.netloc!='2gis.ru' or bool(parsed.query or parsed.fragment) or not match:raise ValueError('Для обновления нужна точная исходная карточка 2ГИС. Найдите компанию в поиске и добавьте её в базу.')
        with self.lock:
            if self.closed:raise ValueError('Приложение закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT company_id FROM review_refresh_operations WHERE id=?',(key,)).fetchone()
                if old:
                    if old[0]!=cid:raise SalesConflict('ID операции принадлежит другой компании')
                    return {'ok':True,'operation_id':key,'replayed':True}
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone() or db.execute("SELECT 1 FROM review_refresh_operations WHERE status IN ('queued','running')").fetchone():raise ValueError('Дождитесь окончания текущего поиска или обновления')
                ts=stamp();job=db.execute('INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)',('map-reviews','Обновление одной карточки 2ГИС','queued','{}',ts,ts)).lastrowid
                db.execute('INSERT INTO review_refresh_operations VALUES (?,?,?,?,?,?)',(key,cid,job,'queued','',ts))
            from .parser_workspace import CITIES
            slug=match['slug'] or next((x['id'] for x in CITIES if x['name'].casefold()==c['city'].casefold()),'')
            self.executor.submit(self.work,key,cid,job,slug,match['id'],c)
        return {'ok':True,'operation_id':key,'replayed':False}
    def work(self,key,cid,job,slug,source_id,c):
        state='failed';error='';found=False
        try:
            with self.store.connect() as db:db.execute("UPDATE review_refresh_operations SET status='running' WHERE id=?",(key,))
            items=gis_browser.fetch({'name':c['city'],'id':slug},c['name'],1,self.stop,visible=True)
            item=next((x for x in items if x.source_id==source_id and (x.name or '').strip().casefold()==c['name'].strip().casefold()),None)
            if item is None:raise ValueError('Источник не подтвердил ту же компанию. Сведения не объединены.')
            if item.rating is None:raise ValueError('Карточка не передала рейтинг. Прежние данные сохранены.')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE');r=db.execute('SELECT payload FROM companies WHERE id=?',(cid,)).fetchone()
                if not r:raise ValueError('Компания была удалена')
                saved=json.loads(r[0]);data=saved.setdefault('parser_data',{});data.update(rating=item.rating,rating_source='2ГИС',rating_url=c['parser_source']['url'],reviews_checked_at=stamp())
                if item.reviews_count is not None:data['reviews_count']=item.reviews_count
                recent=getattr(item,'_latest_review_at',None)
                if recent:data['latest_review_at']=recent
                votes=getattr(item,'_ratings_count',None)
                if votes is not None:data['ratings_count']=votes
                db.execute('UPDATE companies SET payload=?,updated_at=? WHERE id=?',(json.dumps(saved,ensure_ascii=False),stamp(),cid))
            state='completed';found=True
        except Exception as e:error=str(e) if isinstance(e,ValueError) else 'Не удалось прочитать карту. Прежние сведения сохранены.'
        finally:
            if self.stop.is_set():state='interrupted'
            with self.store.connect() as db:
                db.execute('UPDATE review_refresh_operations SET status=?,error=? WHERE id=?',(state,error[:500],key))
                db.execute('UPDATE jobs SET status=?,payload=?,updated_at=? WHERE id=?',(state,json.dumps({'company_id':cid,'network_requested':True,'cost':0,'error':error[:500],'events':['Рейтинг обновлён из той же карточки' if found else 'Прежние сведения сохранены']}),stamp(),job))
    def close(self):
        with self.lock:self.closed=True;self.stop.set()
        self.executor.shutdown(wait=False,cancel_futures=True)
