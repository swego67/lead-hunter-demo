"""Publish only reviewed, saved demo versions to a configured, pinned HTTPS service."""
import json
import threading
from urllib.parse import urlsplit
from .gis_secret import reveal,seal
from .outbound import target_url,public_addresses,PinnedConnection,connect_ip
from .sales_workspace import operation_id,stamp,SalesConflict

_HOST_DNS_LOCK=threading.Lock()

def host_addresses(host,port):
    # Serialize the short DNS phase of concurrent retries without relaxing the
    # shared resolver's bounds or caching an address across requests.
    with _HOST_DNS_LOCK:return sorted(public_addresses(host,port,timeout=8),key=lambda address:':' in address)

class HostingRejected(ValueError):
    """The hosting protocol explicitly rejected a write before publishing it."""

class HostingRevoked(HostingRejected):
    """The server retained a receipt for an already revoked operation."""

def config(store):
    with store.connect() as db:row=db.execute("SELECT payload FROM preferences WHERE key='demo_host_credentials'").fetchone()
    return json.loads(row[0]) if row else {}
def initialize(store):
    with store.connect() as db:db.execute('CREATE TABLE IF NOT EXISTS hosted_demo_operations (id TEXT PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),version INTEGER NOT NULL,hours INTEGER NOT NULL,status TEXT NOT NULL,url TEXT NOT NULL,token TEXT NOT NULL,expires_at TEXT NOT NULL,created_at TEXT NOT NULL)')

def settings(store):
    value=config(store)
    return {'ok':True,'configured':bool(value.get('key')),'url':value.get('url','')}

def save_settings(store,payload):
    if not isinstance(payload,dict) or set(payload)!={'url','key','confirm'} or payload['confirm'] is not True:
        raise ValueError('Подтвердите подключение своего сервиса публикации')
    if not isinstance(payload['url'],str) or not isinstance(payload['key'],str):raise ValueError('Укажите адрес и ключ хостинга')
    url=payload['url'].strip().rstrip('/');parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError('Нужен адрес HTTPS без пути, параметров и пароля')
    target_url(url)
    previous=config(store);key=payload['key'].strip()
    if key and (not 24<=len(key)<=256 or any(ord(c)<33 or ord(c)>126 for c in key)):raise ValueError('Некорректный ключ сервиса публикации')
    if not key and url!=previous.get('url'):raise ValueError('Для нового адреса введите ключ публикации')
    sealed=seal(key) if key else previous.get('key')
    if not sealed:raise ValueError('Введите ключ публикации')
    # Never lose the credentials required to close existing customer links.
    with store.connect() as db:
        if (key or url!=previous.get('url')) and db.execute("SELECT 1 FROM hosted_demo_operations WHERE status='pending' LIMIT 1").fetchone():raise SalesConflict('Сначала проверьте незавершённую публикацию')
        if url!=previous.get('url') and db.execute("SELECT 1 FROM hosted_demo_operations WHERE status IN ('published','pending') LIMIT 1").fetchone():
            raise SalesConflict('Сначала закройте ссылки и проверьте незавершённые публикации текущего хостинга')
    candidate={'url':url,'key':sealed}
    health=exchange(candidate,'GET','/health')
    if health.get('service')!='lead-hunter-demo-access':raise ValueError('По этому адресу нет совместимого сервиса Lead Hunter')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if config(store)!=previous:raise SalesConflict('Подключение изменено в другом окне. Обновите настройки.')
        if (key or url!=previous.get('url')) and db.execute("SELECT 1 FROM hosted_demo_operations WHERE status='pending' LIMIT 1").fetchone():raise SalesConflict('Сначала проверьте незавершённую публикацию')
        if url!=previous.get('url') and db.execute("SELECT 1 FROM hosted_demo_operations WHERE status IN ('published','pending') LIMIT 1").fetchone():raise SalesConflict('Появилась новая публикация. Сначала закройте её доступ.')
        db.execute("INSERT INTO preferences VALUES ('demo_host_credentials',?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload",(json.dumps(candidate),))
    return settings(store)
def exchange(settings,method,path,payload=None):
    base,host,port=target_url(settings['url'])
    if urlsplit(base).scheme!='https':raise ValueError('Хостинг требует HTTPS')
    addresses=host_addresses(host,port)
    connection=PinnedConnection(host,port,addresses[0],20,connect_ip,True)
    try:
        connection.request(method,path,body=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,headers={'Content-Type':'application/json','Authorization':'Bearer '+reveal(settings['key'])})
        response=connection.getresponse();raw=response.read(64001)
        if response.status in (400,401,403,404,413,415):raise HostingRejected('Сервис отклонил публикацию. Проверьте ключ, совместимость сервиса и содержимое версии.')
        if len(raw)>64000:raise ValueError('Некорректный ответ хостинга')
        value=json.loads(raw)
        if response.status==409 and isinstance(value,dict) and value.get('code')=='publication_revoked':raise HostingRevoked('Эта ссылка уже отозвана. Создайте новую публикацию.')
        if response.status not in (200,201) or value.get('ok') is not True:raise ValueError('Хостинг отклонил запрос. Проверьте соединение и настройки сервиса.')
        return value
    finally:connection.close()
def read(store,cid):
    store.company(cid)
    with store.connect() as db:rows=[dict(r) for r in db.execute("SELECT id,version,hours,status,url,expires_at,created_at FROM hosted_demo_operations WHERE company_id=? ORDER BY (status='pending') DESC,rowid DESC LIMIT 20",(cid,))]
    return {'ok':True,'configured':bool(config(store).get('key')),'links':rows}
def publish(store,cid,payload):
    if not isinstance(payload,dict) or set(payload)!={'operation_id','version','hours','confirm'} or payload['confirm'] is not True:raise ValueError('Подтвердите публикацию выбранной версии')
    key=operation_id(payload['operation_id']);version=payload['version'];hours=payload['hours']
    if type(version) is not int or version<1 or type(hours) is not int or not 1<=hours<=720:raise ValueError('Выберите версию и срок 1–720 часов')
    c=store.company(cid)
    if c['is_demo'] or c['lifecycle']!='active':raise ValueError('Для публикации нужна реальная компания в работе')
    settings=config(store)
    if not settings.get('key'):raise ValueError('Сервис публичных демо ещё не настроен')
    html=store.demo_html(cid,version)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if config(store)!=settings:raise SalesConflict('Настройки хостинга изменились. Обновите карточку.')
        row=db.execute('SELECT * FROM hosted_demo_operations WHERE id=?',(key,)).fetchone()
        if row:
            if (row['company_id'],row['version'],row['hours'])!=(cid,version,hours):raise SalesConflict('ID публикации уже использован для другой версии')
            if row['status']=='published':return {'ok':True,'replayed':True,'url':row['url'],'expires_at':row['expires_at']}
            if row['status']=='revoked':raise SalesConflict('Эта ссылка уже отозвана. Создайте новую публикацию.')
        else:
            if db.execute("SELECT 1 FROM hosted_demo_operations WHERE company_id=? AND status='pending'",(cid,)).fetchone():raise SalesConflict('Проверьте предыдущую публикацию перед созданием новой ссылки')
            db.execute('INSERT INTO hosted_demo_operations VALUES (?,?,?,?,?,?,?,?,?)',(key,cid,version,hours,'pending','','','',stamp()))
    try:result=exchange(settings,'POST','/api/publish',{'html':html,'hours':hours,'operation_id':key})
    except HostingRevoked:
        with store.connect() as db:db.execute("UPDATE hosted_demo_operations SET status='revoked' WHERE id=? AND status='pending'",(key,))
        raise
    except HostingRejected:
        with store.connect() as db:db.execute("UPDATE hosted_demo_operations SET status='failed' WHERE id=? AND status='pending'",(key,))
        raise
    import re
    expected=settings['url'].rstrip('/')+'/d/'+str(result.get('token',''))
    if not re.fullmatch('[a-f0-9]{48}',str(result.get('token',''))) or result.get('url')!=expected or not isinstance(result.get('expires_at'),str):raise ValueError('Адрес публикации не подтверждён')
    with store.connect() as db:db.execute("UPDATE hosted_demo_operations SET status='published',url=?,token=?,expires_at=? WHERE id=?",(result['url'],result['token'],result['expires_at'],key))
    return {'ok':True,'url':result['url'],'expires_at':result['expires_at']}
def revoke(store,cid,key):
    operation_id(key)
    with store.connect() as db:row=db.execute('SELECT * FROM hosted_demo_operations WHERE id=? AND company_id=?',(key,cid)).fetchone()
    if not row:raise LookupError('Ссылка не найдена')
    if row['status']=='revoked':return {'ok':True,'replayed':True}
    if not row['token']:raise ValueError('Сначала проверьте результат публикации')
    exchange(config(store),'DELETE','/api/demos/'+row['token'])
    with store.connect() as db:db.execute("UPDATE hosted_demo_operations SET status='revoked' WHERE id=?",(key,))
    return {'ok':True}

def check_version(store):
    settings=config(store)
    if not settings.get('url'):return {'configured':False,'message':'Канал обновлений ещё не подключён'}
    base,host,port=target_url(settings['url']);addresses=host_addresses(host,port)
    connection=PinnedConnection(host,port,addresses[0],6,connect_ip,True)
    try:
        connection.request('GET','/app/version.json',headers={'Accept':'application/json'})
        response=connection.getresponse();raw=response.read(16001)
        if response.status!=200 or len(raw)>16000:raise ValueError('Канал версий временно недоступен')
        data=json.loads(raw)
        import re
        if not isinstance(data.get('version'),str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',data['version']):raise ValueError('Не удалось проверить опубликованную версию')
        from .version import VERSION as current,BUILD as build
        changed=data['version']!=current or data.get('build')!=build
        return {'configured':True,'latest_version':data['version'],'latest_build':data.get('build'),'update_available':changed,'message':('Доступна другая опубликованная сборка: '+data['version'] if changed else 'Установлена актуальная опубликованная сборка '+current+'.'),'download_available':False}
    finally:connection.close()
