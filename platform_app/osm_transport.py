"""Interruptible connected socket for stdlib HTTPResponse, including Windows.

TLS is established/verified by HTTPSConnection before wrapping. Never changes
hosts, certificates, proxy settings or request semantics. No background thread.
"""
import io
import select
import ssl
import time
from urllib.parse import urlsplit
from urllib.request import getproxies


def system_proxy():
    """Opt-in local HTTP CONNECT only; never send proxy credentials or use PAC.

    Read the user's existing OS/environment setting, not another app's config.
    No URL, host or port can be supplied by a parser HTTP payload.
    """
    try:
        proxies=getproxies()
        address=proxies.get('https') or proxies.get('http')
        if not address:raise ValueError('Системный HTTP-прокси не включён. Для обычного подключения к интернету прокси не требуется.')
        if not isinstance(address,str):raise ValueError('Некорректные настройки системного прокси.')
        try:value=urlsplit(address if '://' in address else 'http://'+address)
        except ValueError:raise ValueError('Некорректные настройки системного прокси.') from None
        if value.username is not None or value.password is not None:
            raise ValueError('Прокси с авторизацией пока не поддерживается. Данные учётной записи не отправлялись.')
        if value.scheme!='http' or value.hostname not in ('127.0.0.1','localhost','::1') or value.path not in ('','/') or value.query or value.fragment:
            raise ValueError('Поддерживается только локальный HTTP-прокси VPN-клиента. Произвольный удалённый прокси и PAC не используются.')
        try:port=value.port
        except ValueError:port=None
        if port is None or not 1<=port<=65535:raise ValueError('В системном прокси не задан допустимый порт.')
        return value.hostname,port
    except OSError as exc:raise ValueError('Не удалось прочитать настройки системного прокси.') from exc


def proxy_status():
    try:system_proxy();return {'available':True,'message':'Локальный HTTP-прокси включён в системе. Доступность OSM проверяется отдельным запросом.'}
    except ValueError as exc:return {'available':False,'message':str(exc)}


class RequestCancelled(Exception):pass
class RequestDeadline(TimeoutError):pass


class CancellableSocket:
    def __init__(self, wire, stop, deadline, idle_timeout):
        self.wire=wire;self.stop=stop;self.deadline=deadline;self.idle_timeout=idle_timeout
        self.readers=0;self.closing=False
        wire.setblocking(False)

    def check(self, idle_deadline):
        if self.stop.is_set():raise RequestCancelled()
        current=time.monotonic()
        if current>=self.deadline:raise RequestDeadline()
        if current>=idle_deadline:raise TimeoutError()
        return min(.1,self.deadline-current,idle_deadline-current)

    def wait(self, writing, idle_deadline):
        interval=self.check(idle_deadline)
        select.select([] if writing else [self.wire], [self.wire] if writing else [], [], interval)

    def receive(self, target):
        idle_deadline=time.monotonic()+self.idle_timeout
        while True:
            self.check(idle_deadline)
            try:return self.wire.recv_into(target)
            except (ssl.SSLWantReadError,BlockingIOError):self.wait(False,idle_deadline)
            except ssl.SSLWantWriteError:self.wait(True,idle_deadline)

    def sendall(self, data):
        idle_deadline=time.monotonic()+self.idle_timeout
        pending=memoryview(data)
        while pending:
            self.check(idle_deadline)
            try:
                sent=self.wire.send(pending)
                if not sent:raise ConnectionError('Connection closed')
                pending=pending[sent:]
            except (ssl.SSLWantWriteError,BlockingIOError):self.wait(True,idle_deadline)
            except ssl.SSLWantReadError:self.wait(False,idle_deadline)

    def makefile(self, mode):
        if mode!='rb':raise ValueError('Only binary HTTP response reads are supported')
        self.readers+=1
        return io.BufferedReader(_Reader(self))

    def close(self):
        # http.client closes a Connection: close socket before the body is read.
        # Keep it alive until its HTTPResponse reader has also been closed.
        self.closing=True
        if not self.readers:self.wire.close()

    def release(self):
        self.readers-=1
        if self.closing and not self.readers:self.wire.close()


class _Reader(io.RawIOBase):
    def __init__(self, owner):super().__init__();self.owner=owner
    def readable(self):return True
    def readinto(self, target):return self.owner.receive(target)
    def close(self):
        if not self.closed:
            try:super().close()
            finally:self.owner.release()
