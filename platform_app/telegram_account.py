"""Explicit local Telegram account actions. No background sending or inbox reads."""
import asyncio
import base64
import io
import uuid
import hashlib
import importlib.util
import json
import logging
import re
import threading
import time
from urllib.parse import urlsplit
from .gis_secret import seal,reveal
from .sales_workspace import operation_id,SalesConflict,stamp

class TelegramFailure(ValueError):pass

def username(raw):
    if not isinstance(raw,str):raise ValueError('Выберите Telegram-контакт компании')
    value=raw.strip()
    if value.startswith('@'):value=value[1:]
    elif value.startswith(('https://','http://')):
        p=urlsplit(value)
        if p.hostname not in ('t.me','telegram.me') or p.query or p.fragment:raise ValueError('Нужна прямая ссылка t.me/username')
        value=p.path.strip('/')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{3,31}',value) or value.lower() in ('joinchat','share','proxy','socks','login','addstickers','addemoji','iv','boost'):
        raise ValueError('Нужен публичный username получателя; приглашения и каналы не поддерживаются')
    return value.lower()

class TelegramAccount:
    def __init__(self,store):
        self.qr_state_lock=threading.RLock()
        self.store=store;self.lock=threading.Lock();self.pending=None;self.path=store.path.with_name(store.path.stem+'-telegram.dpapi');self.cooldown=0;self.qr=None;self.qr_thread=None;self.qr_loop=None;self.qr_task=None;self.qr_queue=None
        with store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS telegram_deliveries (
                operation_id TEXT PRIMARY KEY,company_id INTEGER NOT NULL,fingerprint TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,error TEXT NOT NULL DEFAULT '')''')
            db.execute("UPDATE telegram_deliveries SET status='unknown',error='Приложение было закрыто. Проверьте чат; автоматический повтор отключён.' WHERE status='sending'")
    def config(self):
        if not self.path.exists():return {}
        try:return json.loads(reveal(self.path.read_text(encoding='ascii')))
        except Exception:raise TelegramFailure('Не удалось прочитать подключение Telegram для этого пользователя Windows') from None
    def save(self,value):
        # Session is never placed in SQLite, exports, backups or browser state.
        encrypted=seal(json.dumps(value));tmp=self.path.with_suffix('.tmp');tmp.write_text(encrypted,encoding='ascii');tmp.replace(self.path)
    def status(self):
        c=self.config()
        return {'ok':True,'app_configured':bool(self.app_config()),'available':importlib.util.find_spec('telethon') is not None,'connected':bool(c.get('authorized')),'account':c.get('label',''),'login_pending':bool(self.pending and self.pending['expires']>time.time()),'retry_after':max(0,int(max(self.cooldown,c.get('cooldown',0))-time.time())+1),
                'login_step':'password' if self.pending and self.pending.get('password_needed') else 'code' if self.pending else '',
                'qr':{k:v for k,v in self.qr.items() if k in ('id','state','expires','image','error')} if self.qr else None}
    async def client(self,c):
        from telethon import TelegramClient
        from telethon.sessions import StringSession
        # No automatic reconnect/retry after an uncertain send; no update inbox.
        quiet=logging.getLogger('lead_hunter.telegram.silent');quiet.handlers=[logging.NullHandler()];quiet.propagate=False;quiet.setLevel(logging.CRITICAL)
        client=TelegramClient(StringSession(c.get('session','')),c['api_id'],c['api_hash'],request_retries=0,connection_retries=0,retry_delay=0,auto_reconnect=False,flood_sleep_threshold=0,receive_updates=bool(c.get('qr_updates')),timeout=12,base_logger=logging.getLogger('lead_hunter.telegram.silent'))
        try:await client.connect();return client
        except BaseException:
            try:await client.disconnect()
            except Exception:pass
            raise
    def delivery(self,ident):
        operation_id(ident)
        with self.store.connect() as db:row=db.execute('SELECT operation_id,company_id,status,created_at,updated_at,error FROM telegram_deliveries WHERE operation_id=?',(ident,)).fetchone()
        if not row:raise LookupError('Операция отправки не найдена')
        return {'ok':True,'delivery':dict(row)}
    def execute(self,action,payload):
        if not self.lock.acquire(blocking=False):raise TelegramFailure('Дождитесь завершения операции Telegram')
        try:
            if action=='configure-app':
                if set(payload)!={'api_id','api_hash','confirm'} or payload['confirm'] is not True:raise ValueError('Подтвердите настройку приложения')
                self.validate_app(payload)
                if self.pending or self.qr_thread and self.qr_thread.is_alive():raise ValueError('Сначала завершите подключение')
                path=self.path.with_name(self.path.stem+'-app.dpapi')
                temporary=path.with_suffix('.tmp')
                temporary.write_text(seal(json.dumps({k:payload[k] for k in ('api_id','api_hash')})),encoding='ascii');temporary.replace(path)
                return self.status()
            if action=='qr-start':return self.start_qr(payload)
            if action=='qr-cancel':
                if payload!={'confirm':True}:raise ValueError('Подтвердите отмену')
                self.stop_qr();return self.status()
            if action=='qr-password':
                if set(payload)!={'password'} or not isinstance(payload['password'],str) or not 1<=len(payload['password'])<=256:raise ValueError('Введите пароль двухэтапной проверки')
                if not self.qr or self.qr['state']!='password' or not self.qr_loop or not self.qr_queue:raise ValueError('QR-вход не ожидает пароль')
                self.qr.update(state='checking',error='')
                self.qr_loop.call_soon_threadsafe(self.qr_queue.put_nowait,payload['password'])
                return {'ok':True,'step':'qr','message':'Проверяем пароль Telegram…'}
            if self.qr_thread and self.qr_thread.is_alive():
                if action=='disconnect':self.stop_qr()
                else:raise ValueError('Сначала завершите или отмените вход по QR-коду')
            return asyncio.run(asyncio.wait_for(self.perform(action,payload),timeout=40))
        except (ValueError,SalesConflict):raise
        except Exception:
            raise TelegramFailure('Telegram не подтвердил операцию. Проверьте статус; автоматического повтора нет.') from None
        finally:self.lock.release()
    async def perform(self,action,p):
        if importlib.util.find_spec('telethon') is None:raise TelegramFailure('Компонент Telegram не установлен в этой сборке')
        from telethon import errors,functions,types
        if max(self.cooldown,self.config().get('cooldown',0))>time.time() and action!='disconnect':raise TelegramFailure('Telegram ограничил запросы. Дождитесь окончания паузы.')
        if action=='request-code':
            if set(p)!={'api_id','api_hash','phone','confirm'} or p['confirm'] is not True:raise ValueError('Подтвердите подключение своего аккаунта')
            if type(p['api_id']) is not int or p['api_id']<=0 or not isinstance(p['api_hash'],str) or not re.fullmatch('[a-fA-F0-9]{32}',p['api_hash']):raise ValueError('Проверьте api_id и api_hash приложения Telegram')
            if not isinstance(p['phone'],str) or not re.fullmatch(r'\+[0-9]{8,15}',p['phone']):raise ValueError('Номер телефона: + и от 8 до 15 цифр')
            if self.config().get('authorized'):raise ValueError('Сначала отключите текущий аккаунт')
            if self.pending and self.pending['expires']>time.time():raise ValueError('Код уже запрошен. Введите его или отключите незавершённое подключение.')
            c={k:p[k] for k in ('api_id','api_hash','phone')};client=await self.client(c)
            try:
                sent=await client.send_code_request(c['phone']);c.update(session=client.session.save(),phone_code_hash=sent.phone_code_hash,expires=time.time()+300);self.pending=c
                return {'ok':True,'step':'code','message':'Код запрошен у Telegram. Введите его здесь.'}
            except errors.FloodWaitError as e:self.cooldown=time.time()+e.seconds;raise TelegramFailure('Telegram ограничил запрос кода. Повторите после паузы.') from None
            except errors.RPCError:raise TelegramFailure('Telegram отклонил запрос кода. Проверьте номер и API-приложение.') from None
            finally:await client.disconnect()
        if action=='sign-in':
            if set(p)-{'code','password'}:raise ValueError('Неверные поля входа')
            c=self.pending
            if not c or c['expires']<time.time():self.pending=None;raise ValueError('Запрос входа истёк. Запросите новый код.')
            code=p.get('code','');password=p.get('password','')
            if not isinstance(code,str) or not isinstance(password,str) or len(password)>256 or not password and not re.fullmatch(r'[0-9]{4,8}',code):raise ValueError('Проверьте код входа')
            client=await self.client(c)
            try:
                try:
                    me=await client.sign_in(password=password) if password else await client.sign_in(c['phone'],code,phone_code_hash=c['phone_code_hash'])
                except errors.SessionPasswordNeededError:
                    c['password_needed']=True
                    return {'ok':True,'step':'password','message':'Введите пароль двухэтапной проверки Telegram.'}
                if me.bot:raise ValueError('Подключите личный аккаунт, а не бота')
                saved={'api_id':c['api_id'],'api_hash':c['api_hash'],'session':client.session.save(),'authorized':True,'sender_id':me.id,'label':('@'+me.username) if me.username else (me.first_name or 'Личный аккаунт')}
                self.save(saved);self.pending=None;return self.status()
            except errors.FloodWaitError as e:self.cooldown=time.time()+e.seconds;raise TelegramFailure('Telegram ограничил вход. Дождитесь окончания паузы.') from None
            except errors.RPCError:raise TelegramFailure('Telegram не принял код или пароль. Проверьте ввод; значения не сохранены.') from None
            finally:await client.disconnect()
        c=self.config()
        if action=='disconnect':
            if p!={'confirm':True}:raise ValueError('Подтвердите отключение')
            self.pending=None
            if c.get('authorized'):
                client=await self.client(c)
                try:await client.log_out()
                except Exception:raise TelegramFailure('Telegram не подтвердил выход. Подключение сохранено; можно завершить сессию в официальном Telegram.') from None
                finally:await client.disconnect()
            self.path.unlink(missing_ok=True);return self.status()
        if action!='send':raise ValueError('Неизвестная операция Telegram')
        if set(p)!={'operation_id','company_id','username','body','reviewed'} or p['reviewed'] is not True:raise ValueError('Проверьте получателя и текст перед отправкой')
        ident=operation_id(p['operation_id']);cid=p['company_id'];body=p['body']
        if type(cid) is not int or cid<=0 or not isinstance(body,str) or not body.strip() or len(body)>4096:raise ValueError('Сообщение: от 1 до 4096 символов')
        target=username(p['username']);company=self.store.company(cid)
        if company['is_demo'] or company['lifecycle']!='active':raise ValueError('Отправка доступна только активным реальным компаниям')
        allowed=[]
        for contact in company.get('contact_methods',[]):
            if contact.get('kind')=='telegram':
                try:allowed.append(username(contact['url']))
                except ValueError:pass
        if target not in allowed:raise ValueError('Этот Telegram-контакт не принадлежит выбранной карточке. Сначала исправьте контакты компании.')
        if not c.get('authorized'):raise ValueError('Сначала подключите личный аккаунт Telegram')
        digest=hashlib.sha256(json.dumps([c['sender_id'],cid,target,body],ensure_ascii=False).encode()).hexdigest()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT * FROM telegram_deliveries WHERE operation_id=? OR fingerprint=?',(ident,digest)).fetchone()
            if old:
                if old['fingerprint']!=digest:raise SalesConflict('ID отправки уже использован для другого текста')
                return {'ok':True,'delivery':dict(old),'replayed':True}
            db.execute('INSERT INTO telegram_deliveries VALUES (?,?,?,?,?,?,?)',(ident,cid,digest,'sending',stamp(),stamp(),''))
        result='unknown';reason='Исход отправки неизвестен. Проверьте чат в Telegram. Повтор автоматически не выполняется.';client=None
        try:
            client=await self.client(c)
            entity=await client.get_entity(target)
            if not isinstance(entity,types.User) or entity.bot or entity.deleted:
                result='failed';reason='Получатель не является личным аккаунтом. Боты, группы и каналы исключены.'
            else:
                # Persisted operation ID determines Telegram's duplicate-prevention ID.
                random_id=int.from_bytes(hashlib.sha256(ident.encode()).digest()[:8],'big',signed=True)
                await client(functions.messages.SendMessageRequest(peer=await client.get_input_entity(entity),message=body,random_id=random_id,no_webpage=True))
                result='sent';reason=''
        except errors.FloodWaitError as e:
            self.cooldown=time.time()+e.seconds;c['cooldown']=self.cooldown;self.save(c);result='blocked';reason='Telegram ограничил отправку. Очередь остановлена.'
        except errors.PeerFloodError:
            self.cooldown=time.time()+86400;c['cooldown']=self.cooldown;self.save(c);result='blocked';reason='Telegram запретил новые обращения. Отправка остановлена; проверьте аккаунт в Telegram.'
        except errors.RPCError:result='failed';reason='Telegram отклонил сообщение. Возможны настройки приватности или ограничения аккаунта.'
        except ValueError:result='failed';reason='Telegram-получатель не найден. Проверьте username.'
        except Exception:pass
        finally:
            with self.store.connect() as db:
                db.execute('UPDATE telegram_deliveries SET status=?,error=?,updated_at=? WHERE operation_id=?',(result,reason,stamp(),ident))
                if result=='sent':
                    # Confirmed API acceptance is recorded separately from a reply or sale.
                    current=db.execute('SELECT status FROM companies WHERE id=?',(cid,)).fetchone()
                    if current:
                        reminder=db.execute('SELECT next_contact FROM interactions WHERE company_id=? ORDER BY id DESC LIMIT 1',(cid,)).fetchone()
                        db.execute('INSERT INTO interactions(company_id,status,note,next_contact,created_at) VALUES (?,?,?,?,?)',(cid,current[0],'Telegram: сообщение отправлено через API. Ответ клиента не установлен.',reminder[0] if reminder else '',stamp()))
            if client:
                try:await client.disconnect()
                except Exception:pass
        return {'ok':True,'delivery':{'operation_id':ident,'company_id':cid,'status':result,'error':reason},'retry_after':max(0,int(self.cooldown-time.time()))}
    @staticmethod
    def validate_app(p):
        if type(p.get('api_id')) is not int or p['api_id']<=0 or not isinstance(p.get('api_hash'),str) or not re.fullmatch('[a-fA-F0-9]{32}',p['api_hash']):raise ValueError('Проверьте API ID и API Hash')
    def app_config(self):
        path=self.path.with_name(self.path.stem+'-app.dpapi')
        if path.exists():
            try:
                c=json.loads(reveal(path.read_text(encoding='ascii')));self.validate_app(c);return c
            except Exception:raise TelegramFailure('Настройка приложения Telegram недоступна для этого пользователя Windows') from None
        c=self.config()
        return {k:c[k] for k in ('api_id','api_hash')} if c.get('api_id') and c.get('api_hash') else {}
    def start_qr(self,p):
        if p=={'confirm':True}:
            app=self.app_config()
            if not app:raise ValueError('Разработчик ещё не настроил подключение Telegram для Lead Hunter')
            p={**app,**p}
        if set(p)!={'api_id','api_hash','confirm'} or p['confirm'] is not True:raise ValueError('Подтвердите QR-вход')
        if type(p['api_id']) is not int or p['api_id']<=0 or not isinstance(p['api_hash'],str) or not re.fullmatch('[a-fA-F0-9]{32}',p['api_hash']):raise ValueError('Проверьте API ID и API Hash')
        if self.config().get('authorized'):raise ValueError('Аккаунт уже подключён')
        if self.pending:raise ValueError('Сначала отмените вход по номеру')
        if self.qr_thread and self.qr_thread.is_alive():raise ValueError('QR-вход уже запущен')
        if max(self.cooldown,self.config().get('cooldown',0))>time.time():raise ValueError('Дождитесь окончания паузы Telegram')
        state={'id':uuid.uuid4().hex,'state':'creating','expires':time.time()+30,'image':'','error':''};self.qr=state
        ready=threading.Event()
        c={'api_id':p['api_id'],'api_hash':p['api_hash'],'qr_updates':True}
        def run():
            try:asyncio.run(self.qr_worker(c,state,ready))
            except BaseException:
                if state['state'] not in ('cancelled','completed'):state.update(state='error',image='',error='QR-вход не завершён. Повторите подключение.')
            finally:ready.set()
        self.qr_thread=threading.Thread(target=run,name='telegram-qr-login',daemon=True);self.qr_thread.start()
        ready.wait(15)
        return {'ok':True,'step':'qr','message':'Откройте Telegram на телефоне → Настройки → Устройства → Подключить устройство.'}
    async def qr_worker(self,c,state,ready):
        from telethon import errors
        import segno
        client=None
        self.qr_loop=asyncio.get_running_loop();self.qr_task=asyncio.current_task();self.qr_queue=asyncio.Queue()
        try:
            client=await asyncio.wait_for(self.client(c),timeout=15)
            qr=await asyncio.wait_for(client.qr_login(),timeout=15)
            image=io.BytesIO();segno.make(qr.url,error='m').save(image,kind='png',scale=6,border=4,dark='#000',light='#fff')
            # Register the update waiter before exposing the scannable token.
            waiter=asyncio.create_task(qr.wait());await asyncio.sleep(0)
            state.update(state='waiting',expires=qr.expires.timestamp(),image='data:image/png;base64,'+base64.b64encode(image.getvalue()).decode('ascii'));ready.set()
            try:me=await waiter
            except errors.SessionPasswordNeededError:
                state.update(state='password',image='',expires=time.time()+180)
                while True:
                    password=await asyncio.wait_for(self.qr_queue.get(),timeout=max(.1,state['expires']-time.time()))
                    try:me=await asyncio.wait_for(client.sign_in(password=password),timeout=20);break
                    except errors.PasswordHashInvalidError:state.update(state='password',error='Пароль не принят. Проверьте ввод.')
                    finally:password=None
            with self.qr_state_lock:
                if state['state']=='cancelled':return
                if me.bot:raise ValueError('Требуется личный аккаунт')
                self.save({'api_id':c['api_id'],'api_hash':c['api_hash'],'session':client.session.save(),'authorized':True,'sender_id':me.id,'label':('@'+me.username) if me.username else (me.first_name or 'Личный аккаунт')})
                state.update(state='completed',image='',error='')
        except asyncio.TimeoutError:state.update(state='expired',image='',error='Срок QR-входа истёк. Создайте новый QR-код.')
        except asyncio.CancelledError:state.update(state='cancelled',image='',error='')
        except errors.FloodWaitError as e:self.cooldown=time.time()+e.seconds;state.update(state='error',image='',error='Telegram ограничил вход. Дождитесь окончания паузы.')
        except Exception:state.update(state='error',image='',error='Telegram не подтвердил QR-вход. Проверьте подключение и API-приложение.')
        finally:
            ready.set()
            if client:
                try:await client.disconnect()
                except Exception:pass
            self.qr_loop=None;self.qr_task=None;self.qr_queue=None
    def stop_qr(self):
        with self.qr_state_lock:
            if self.qr and self.qr['state']!='completed':self.qr.update(state='cancelled',image='',error='')
        if self.qr_loop and self.qr_task:
            try:self.qr_loop.call_soon_threadsafe(self.qr_task.cancel)
            except RuntimeError:pass
        if self.qr_thread and self.qr_thread.is_alive():self.qr_thread.join(timeout=3)
        if self.qr_thread and self.qr_thread.is_alive():raise ValueError('QR-подключение ещё закрывается. Повторите отмену через несколько секунд.')
    def close(self):
        self.pending=None
        try:self.stop_qr()
        except ValueError:pass

