"""Authenticated pilot gateway; the existing workspace stays loopback-only."""
import asyncio
from collections import OrderedDict,deque
import json
import logging
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web
from yarl import URL

from .server_auth import Accounts
from .server_browser import BrowserPortal
from .server_queue import SearchQueue
from .publications import DemoReader,read_demo
from .server import create_server

STATIC=Path(__file__).with_name('server_static')
MAX_BODY=35_000_000
MAX_RESPONSE=90_000_000
log=logging.getLogger(__name__)

def failure(message,status=400):return web.json_response({'ok':False,'error':message},status=status)

class RateLimits:
    def __init__(self):self.buckets=OrderedDict()
    def allow(self,key,count,seconds):
        now=time.monotonic();bucket=self.buckets.pop(key,deque())
        while bucket and bucket[0]<=now-seconds:bucket.popleft()
        allowed=len(bucket)<count
        if allowed:bucket.append(now)
        self.buckets[key]=bucket
        while len(self.buckets)>2048:self.buckets.popitem(last=False)
        return allowed

class ServerReader(DemoReader):
    public=True
    def __init__(self,path,origin):super().__init__(path);self.public_origin=origin
    def origin(self):return self.public_origin
    def describe(self,result):return {**super().describe(result),'mode':'server'}

class Worker:
    def __init__(self,root,uid,origin,queue):
        self.uid=uid;self.path=root/'workspaces'/uid/'platform.sqlite3'
        if not re.fullmatch('[a-f0-9]{32}',uid):raise ValueError('Неверный участник')
        self.token=secrets.token_hex(32)
        self.server=create_server(self.path,desktop_token=self.token)
        self.server.workspace.demo_reader=ServerReader(self.path,origin+'/shared/'+uid)
        self.portal=BrowserPortal();parser=self.server.workspace.parser
        parser.browser_portal=self.portal;parser.work_gate=queue.for_user(uid)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,name='pilot-workspace')
        self.thread.start();self.origin=self.server.workspace.base_url
    def close(self):
        self.portal.clear();self.server.shutdown();self.server.server_close()
        self.server.workspace.close();self.thread.join(timeout=5)

class Gateway:
    def __init__(self,root,origin,*,allow_http=False,proxy_kind='cloudflare',ingress_origin=None,bridge_key=None):
        parsed=urlsplit(origin)
        if (parsed.scheme!='https' and not (allow_http and parsed.scheme=='http' and parsed.hostname=='127.0.0.1')) or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:raise ValueError('Нужен точный HTTPS origin')
        self.root=Path(root).resolve();self.origin=origin;self.host=parsed.netloc
        if ingress_origin:self.host=urlsplit(ingress_origin).netloc
        self.bridge_key=bridge_key
        self.secure=parsed.scheme=='https';self.cookie='__Host-lh-session' if self.secure else 'lh-test-session'
        self.proxy_kind=proxy_kind
        self.accounts=Accounts(self.root);self.queue=SearchQueue();self.workers={};self.worker_lock=asyncio.Lock()
        # A development rebuild must not switch HTML to assets which the
        # published CDN does not have yet. Deploy this snapshot with the CDN.
        index=self.root/'ui'/'index.html'
        self.ui_index=index.read_bytes() if index.is_file() and not index.is_symlink() else None
        self.limits=RateLimits();self.inflight=asyncio.Semaphore(8);self.http=None
        self.app=web.Application(client_max_size=MAX_BODY,middlewares=[self.security])
        self.app.router.add_route('*','/{tail:.*}',self.route)
        self.app.on_startup.append(self.start);self.app.on_cleanup.append(self.close)
        self.app.on_response_prepare.append(self.prepare)
    async def prepare(self,request,response):
        # Also apply to rejections returned before the main handler.
        preview=request.path.startswith(('/preview/','/template-preview/','/demo-draft/'))
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'SAMEORIGIN' if preview else 'DENY','X-Robots-Tag':'noindex, nofollow, noarchive'})
        response.headers.pop('Server',None)
        if self.secure:response.headers['Strict-Transport-Security']='max-age=86400'
    async def start(self,app):
        self.http=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=100,connect=5),trust_env=False,auto_decompress=False,cookie_jar=aiohttp.DummyCookieJar(),connector=aiohttp.TCPConnector(limit=16))
        self.housekeeper=asyncio.create_task(self.reap())
    async def reap(self):
        while True:
            await asyncio.sleep(15)
            enabled={u['id'] for u in self.accounts.users() if u['enabled']}
            async with self.worker_lock:
                retired=[self.workers.pop(uid) for uid in list(self.workers) if uid not in enabled]
            await asyncio.gather(*(asyncio.to_thread(worker.close) for worker in retired))
    async def close(self,app):
        if getattr(self,'housekeeper',None):
            self.housekeeper.cancel()
            try:await self.housekeeper
            except asyncio.CancelledError:pass
        if self.http:await self.http.close()
        await asyncio.gather(*(asyncio.to_thread(worker.close) for worker in self.workers.values()))
    async def worker(self,uid):
        async with self.worker_lock:
            if uid not in self.workers:
                self.workers[uid]=await asyncio.to_thread(Worker,self.root,uid,self.origin,self.queue)
            return self.workers[uid]
    def session(self,request):return self.accounts.session(request.cookies.get(self.cookie,''))
    def visitor_ip(self,request):
        if self.bridge_key:return request.headers.get('X-LH-Visitor-IP',request.remote or 'unknown')[:80]
        if self.proxy_kind=='cloudflare':return request.headers.get('CF-Connecting-IP',request.remote or 'unknown')[:80]
        return request.headers.get('X-Forwarded-For',request.remote or 'unknown').split(',')[-1].strip()[:80]
    @web.middleware
    async def security(self,request,handler):
        # A local cloudflared connector is the only supported ingress. Never
        # trust forwarded Host/proto to decide the public origin.
        response=None
        try:
            if self.bridge_key and (not secrets.compare_digest(request.headers.get('X-LH-Bridge',''),self.bridge_key) or request.headers.get('X-LH-Public-Origin')!=self.origin):return failure('Прямой доступ к серверу недоступен',403)
            if len(request.headers.getall('Host',[]))!=1 or request.headers.get('Host')!=self.host:return failure('Неверный адрес сервиса',421)
            if self.secure and request.headers.get('X-Forwarded-Proto','').lower()!='https':
                log.warning('TLS ingress proto=%r forwarded-proto=%r',request.headers.getall('X-Forwarded-Proto',[]),re.findall(r'proto=([^;, ]+)',request.headers.get('Forwarded','')))
                return web.Response(status=308,headers={'Location':self.origin+'/server/login'}) if request.method=='GET' else failure('Требуется HTTPS',403)
            if request.method not in ('GET','HEAD','POST'):return failure('Метод недоступен',405)
            if request.headers.get('Content-Encoding') or len(request.raw_path)>8192:return failure('Неподдерживаемый запрос',400)
            if request.method=='POST':
                if request.headers.getall('Origin',[])!=[self.origin] or request.headers.get('Sec-Fetch-Site')=='cross-site':return failure('Запрос с другого сайта отклонён',403)
                if request.content_type!='application/json':return failure('Ожидается JSON',415)
            if request.content_length and request.content_length>MAX_BODY:return failure('Файл слишком большой',413)
            if not self.limits.allow('global',80,1):return failure('Слишком много запросов. Повторите позже.',429)
            response=await handler(request)
        except web.HTTPRequestEntityTooLarge:response=failure('Размер файла превышает лимит',413)
        except (ValueError,UnicodeError,json.JSONDecodeError):response=failure('Проверьте параметры запроса',400)
        except (asyncio.TimeoutError,aiohttp.ClientError):response=failure('Сервер не ответил вовремя. Проверьте сохранённое состояние перед повтором.',504)
        except Exception:
            log.exception('Pilot request failed');response=failure('Ошибка сервера. Сохранённые данные не удалены.',500)
        preview=request.path.startswith(('/preview/','/template-preview/','/demo-draft/'))
        response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'SAMEORIGIN' if preview else 'DENY','X-Robots-Tag':'noindex, nofollow, noarchive','Permissions-Policy':'camera=(), microphone=(), payment=()'})
        if self.secure:response.headers['Strict-Transport-Security']='max-age=86400'
        response.headers.setdefault('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        return response
    async def body(self,request,limit=MAX_BODY):
        chunks=[];size=0
        async with asyncio.timeout(30):
            async for part in request.content.iter_chunked(65536):
                size+=len(part)
                if size>limit:raise web.HTTPRequestEntityTooLarge(max_size=limit,actual_size=size)
                chunks.append(part)
        return b''.join(chunks)
    async def route(self,request):
        path=request.path
        if request.method=='GET' and path=='/server/health':return web.json_response({'ok':True,'mode':'pilot'})
        if request.method=='GET' and path in ('/server/login','/server/login.js','/server/login.css'):
            name={'/server/login':'login.html','/server/login.js':'login.js','/server/login.css':'login.css'}[path]
            return web.Response(body=(STATIC/name).read_bytes(),content_type={'html':'text/html','js':'application/javascript','css':'text/css'}[name.split('.')[-1]])
        if path=='/server/login' and request.method=='POST':
            # cloudflared overwrites this field; gateway itself only binds loopback.
            ip=self.visitor_ip(request)
            if not self.limits.allow('login:'+ip,8,300) or not self.limits.allow('logins',50,300):return failure('Слишком много попыток. Подождите пять минут.',429)
            value=json.loads(await self.body(request,1024))
            if not isinstance(value,dict) or set(value)!={'code'}:return failure('Введите код приглашения')
            result=self.accounts.login(value['code'])
            if not result:return failure('Приглашение неверно или доступ отозван',401)
            response=web.json_response({'ok':True})
            response.set_cookie(self.cookie,result['token'],secure=self.secure,httponly=True,samesite='Strict',path='/',max_age=max(0,result['expires']-int(time.time())))
            return response
        shared=re.fullmatch(r'/shared/([a-f0-9]{32})/d/([a-f0-9]{48})',path)
        if shared and request.method in ('GET','HEAD'):
            uid,token=shared.groups()
            if not any(u['id']==uid and u['enabled'] for u in self.accounts.users()):return failure('Демо недоступно',404)
            target=self.root/'workspaces'/uid/'platform.sqlite3'
            if not target.is_file():return failure('Демо не найдено',404)
            status,html=await asyncio.to_thread(read_demo,target,token)
            content=html if status==200 else '<!doctype html><meta charset="utf-8"><p>Срок доступа завершён или ссылка отозвана.</p>'
            return web.Response(text=content,status=status,content_type='text/html',headers={'Content-Security-Policy':"default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox; base-uri 'none'; form-action 'none'; frame-src 'none'; object-src 'none'; frame-ancestors 'none'"})
        account=self.session(request)
        if not account:
            if request.method=='GET' and path in ('/','/react/','/react'):return web.Response(status=302,headers={'Location':'/server/login'})
            return failure('Сессия истекла. Войдите по приглашению.',401)
        if not self.limits.allow('user:'+account['id'],360,60):return failure('Слишком много запросов. Повторите через минуту.',429)
        if request.method=='POST' and not secrets.compare_digest(request.headers.get('X-LH-CSRF',''),account['csrf']):return failure('Обновите страницу для подтверждения сессии',403)
        if path=='/server/session' and request.method=='GET':return web.json_response({'ok':True,'name':account['name'],'csrf':account['csrf'],'expires':account['expires'],'queue':self.queue.status(account['id']),'mode':'server'})
        if path=='/server/logout' and request.method=='POST':
            self.accounts.logout(request.cookies.get(self.cookie,''));response=web.json_response({'ok':True});response.del_cookie(self.cookie,path='/',secure=self.secure,samesite='Strict');return response
        if self.ui_index is not None and path in ('/','/react/','/react/index.html') and request.method=='GET':
            return web.Response(body=self.ui_index.replace(b'<html ',b'<html data-server-mode="1" ',1),content_type='text/html',headers={'Content-Security-Policy':"default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; font-src 'self'; style-src 'self'; script-src 'self'; frame-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        worker=await self.worker(account['id'])
        if request.method=='POST' and path not in ('/server/browser','/api/system/reset'):
            used=await asyncio.to_thread(lambda:sum(p.stat().st_size for p in worker.path.parent.rglob('*') if p.is_file()))
            if used>512*1024*1024:return failure('Пространство заняло более 512 МБ. Сохраните резервную копию и обратитесь к владельцу.',507)
        if path=='/api/location' and request.method=='GET' and not request.query_string:
            from .location import locate_ip
            return web.json_response(await asyncio.to_thread(locate_ip,self.visitor_ip(request)))
        if path=='/server/browser':
            if request.method=='GET':return web.json_response(worker.portal.read())
            if request.method=='POST':worker.portal.command(json.loads(await self.body(request,2048)));return web.json_response({'ok':True})
        # Retain the application's own route/data validation. No arbitrary host,
        # filesystem, desktop controls or proxy-provided headers reach it.
        if not (path in ('/','/react','/react/','/brand.svg') or path.startswith(('/react/assets/','/api/','/preview/','/demo-draft/','/demo-export/','/template-preview/','/demo-assets/','/demo-art/','/screenshots/','/backups/','/export','/demo-card/','/demo-qr/'))):return failure('Страница не найдена',404)
        if request.method=='POST' and path in ('/api/cloud-ai/key','/api/hosting/settings'):return failure('Общее подключение управляется владельцем сервиса',403)
        async with self.inflight:
            data=await self.body(request) if request.method=='POST' else None
            headers={'X-Lead-Hunter-Session':worker.token,'Content-Type':'application/json','Origin':worker.origin}
            async with self.http.request('GET' if request.method=='HEAD' else request.method,URL(worker.origin+request.raw_path,encoded=True),headers=headers,data=data,allow_redirects=False) as upstream:
                chunks=[];size=0
                async for part in upstream.content.iter_chunked(65536):
                    size+=len(part)
                    if size>MAX_RESPONSE:return failure('Ответ слишком большой',502)
                    chunks.append(part)
                body=b''.join(chunks)
                returned={key:upstream.headers[key] for key in ('Content-Type','Content-Disposition','Content-Security-Policy','Location') if key in upstream.headers}
                if 'Location' in returned and (not returned['Location'].startswith('/') or returned['Location'].startswith('//')):return failure('Неподдерживаемый переход',502)
                if path in ('/','/react/','/react/index.html') and upstream.status==200:
                    body=body.replace(b'<html ',b'<html data-server-mode="1" ',1)
                if path=='/api/system' and upstream.status==200:
                    value=json.loads(body);value['data_directory']='Сервер · личное рабочее пространство';value['logs_directory']='Сервер · журнал владельца';body=json.dumps(value,ensure_ascii=False).encode()
                return web.Response(body=body,status=upstream.status,headers=returned)
