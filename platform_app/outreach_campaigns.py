"""Durable, explicit AI draft batches. Never sends messages or opens contacts."""
import hashlib,json,threading,time
from .sales_workspace import operation_id,SalesConflict,stamp
from .domain import text

class OutreachCampaigns:
 def __init__(self,store,cloud):
  self.store=store;self.cloud=cloud;self.lock=threading.Lock();self.stop=threading.Event();self.thread=None
  with store.connect() as db:
   db.execute('CREATE TABLE IF NOT EXISTS outreach_campaigns(id TEXT PRIMARY KEY,digest TEXT NOT NULL,parameters TEXT NOT NULL,rows TEXT NOT NULL,status TEXT NOT NULL,error TEXT NOT NULL,created_at TEXT NOT NULL)')
   db.execute("UPDATE outreach_campaigns SET status='paused',error='Приложение было закрыто. Готовые черновики сохранены; продолжение только вручную.' WHERE status IN ('queued','running')")
 def read(self,key=None):
  with self.store.connect() as db:
   row=db.execute('SELECT * FROM outreach_campaigns WHERE id=?',(operation_id(key),)).fetchone() if key else db.execute('SELECT * FROM outreach_campaigns ORDER BY rowid DESC LIMIT 1').fetchone()
  if not row:
   if key:raise LookupError('Подготовка не найдена')
   return {'ok':True,'campaign':None}
  c=dict(row);c.pop('digest');c['parameters']=json.loads(c['parameters']);c['rows']=json.loads(c['rows'])
  return {'ok':True,'campaign':c}
 def write(self,key,rows,status,error=''):
  with self.store.connect() as db:db.execute('UPDATE outreach_campaigns SET rows=?,status=?,error=? WHERE id=?',(json.dumps(rows,ensure_ascii=False),status,error[:1000],key))
 def start(self,p):
  if set(p)!={'operation_id','company_ids','category','service','confirm'} or p['confirm'] is not True:raise ValueError('Подтвердите ИИ-подготовку для выбранных организаций')
  key=operation_id(p['operation_id']);category=text(p['category'],'Отрасль',120,True);service=text(p['service'],'Предложение',300,True);ids=p['company_ids']
  if not isinstance(ids,list) or not 1<=len(ids)<=50 or any(type(i) is not int or i<=0 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Выберите от 1 до 50 разных организаций')
  digest=hashlib.sha256(json.dumps([sorted(ids),category,service],ensure_ascii=False).encode()).hexdigest()
  with self.lock:
   with self.store.connect() as db:old=db.execute('SELECT digest FROM outreach_campaigns WHERE id=?',(key,)).fetchone()
   if old:
    if old[0]!=digest:raise SalesConflict('ID подготовки уже использован для другого набора')
    return {**self.read(key),'replayed':True}
   if self.thread and self.thread.is_alive():raise ValueError('Дождитесь завершения текущей подготовки')
   if not self.cloud.status()['available']:raise ValueError('ИИ сейчас недоступен. Сохранённые черновики не изменены.')
   rows=[]
   for cid in ids:
    c=self.store.company(cid)
    if c['category'].strip().casefold()!=category.casefold():raise ValueError('В одну подготовку входят только организации выбранной отрасли')
    score=(c.get('prospect_assessment') or {}).get('score',0)
    reason='Демонстрационная запись' if c['is_demo'] else 'Организация неактивна' if c['lifecycle']!='active' else 'Организация отмечена закрытой' if (c.get('parser_data') or {}).get('business_closed') else 'Сохранённый черновик оставлен без замены' if c.get('draft') else ''
    rows.append({'company_id':cid,'name':c['name'],'score':score,'revision':(c.get('draft') or {}).get('revision',0),'status':'skipped' if reason else 'pending','error':reason,'operation_id':hashlib.sha256((key+':'+str(cid)).encode()).hexdigest()[:32]})
   rows.sort(key=lambda r:(-r['score'],r['company_id']))
   parameters={'category':category,'service':service,'company_ids':ids}
   with self.store.connect() as db:
    db.execute('BEGIN IMMEDIATE')
    if db.execute("SELECT 1 FROM outreach_campaigns WHERE status IN ('queued','running')").fetchone():raise ValueError('Подготовка уже идёт')
    db.execute('INSERT INTO outreach_campaigns VALUES (?,?,?,?,?,?,?)',(key,digest,json.dumps(parameters,ensure_ascii=False),json.dumps(rows,ensure_ascii=False),'queued','',stamp()))
   self.launch(key)
  return self.read(key)
 def launch(self,key):
  self.stop.clear();self.thread=threading.Thread(target=self.worker,args=(key,),daemon=True,name='outreach-drafts');self.thread.start()
 def control(self,key,p):
  if set(p)!={'action'} or p['action'] not in ('pause','resume'):raise ValueError('Выберите паузу или продолжение')
  with self.lock:
   c=self.read(key)['campaign']
   if p['action']=='pause':
    if c['status'] in ('queued','running'):self.stop.set()
    return self.read(key)
   if self.thread and self.thread.is_alive():raise ValueError('Текущая операция ещё завершается')
   if c['status'] not in ('paused','failed'):return self.read(key)
   for row in c['rows']:
    if row['status']=='failed':
     row['operation_id']=hashlib.sha256((row['operation_id']+':retry:'+stamp()).encode()).hexdigest()[:32];row['status']='pending'
   self.write(key,c['rows'],'queued');self.launch(key)
   return self.read(key)
 def worker(self,key):
  c=self.read(key)['campaign'];rows=c['rows'];self.write(key,rows,'running')
  try:
   for row in rows:
    if row['status'] in ('saved','skipped','conflict'):continue
    if self.stop.is_set():self.write(key,rows,'paused','Подготовка приостановлена; готовые тексты сохранены.');return
    company=self.store.company(row['company_id'])
    if company['is_demo'] or company['lifecycle']!='active':row.update(status='skipped',error='Запись больше недоступна для подготовки');self.write(key,rows,'running');continue
    try:operation=self.cloud.read(row['company_id'],row['operation_id'])
    except LookupError:operation=None
    if not operation:
     self.cloud.start(row['company_id'],{'operation_id':row['operation_id'],'service':c['parameters']['service'],'tone':'friendly','confirm':True})
    row.update(status='generating',error='');self.write(key,rows,'running');deadline=time.monotonic()+180
    while True:
     operation=self.cloud.read(row['company_id'],row['operation_id'])
     if operation['status'] not in ('queued','running'):break
     if time.monotonic()>deadline:raise ValueError('Результат ИИ ещё не подтверждён. Продолжение перечитает ту же операцию без повторной генерации.')
     time.sleep(.3)
    if operation['status']!='completed':
     row.update(status='failed',error=operation.get('error') or 'ИИ не подготовил текст')
     self.write(key,rows,'paused',row['error']+' Готовые черновики сохранены. Новые запросы остановлены.');return
    current=self.store.company(row['company_id'])
    if current['lifecycle']!='active':row.update(status='skipped',error='Организация убрана из активной базы');self.write(key,rows,'running');continue
    row['body']=operation['body']
    try:self.store.save_draft(row['company_id'],operation['body'],row['revision']);row.update(status='saved',error='')
    except SalesConflict:row.update(status='conflict',error='Черновик изменён в другом окне. Новый текст не перезаписал ваши правки.')
    except Exception as e:
     # DraftConflict is deliberately handled without a second write attempt.
     if type(e).__name__=='DraftConflict':row.update(status='conflict',error='Черновик изменён в другом окне. Ваш текст сохранён; результат ИИ доступен для сравнения.')
     else:raise
    self.write(key,rows,'running')
   self.write(key,rows,'completed')
  except Exception as e:self.write(key,rows,'paused',str(e)[:800] if isinstance(e,(ValueError,LookupError)) else 'Подготовка прервана. Готовые черновики сохранены; проверьте состояние перед продолжением.')
 def close(self):self.stop.set()
