"""Bounded, pinned public HTTP transport for the site-analysis browser.

Chromium receives fulfilled responses and has no working direct HTTP proxy.
Every redirect/resource is a new checked request. No route.fetch/continue is used.
"""
import http.client
import ipaddress
import queue
import re
import socket
import ssl
import threading
import time
import zlib
from urllib.parse import urlsplit, urlunsplit, urljoin

_DNS_SLOTS = threading.BoundedSemaphore(2)


class NetworkDenied(ValueError):
    pass


def target_url(raw):
    if not isinstance(raw, str) or len(raw) > 4000 or any(c.isspace() or ord(c)<32 for c in raw) or "\\" in raw:
        raise NetworkDenied("Некорректный адрес сайта")
    try:
        parts = urlsplit(raw)
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        port = parts.port or (443 if parts.scheme == "https" else 80)
        if parts.scheme not in ("http", "https") or not host or parts.username or parts.password or port not in (80,443):
            raise ValueError()
        if "%" in host or host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home")):
            raise ValueError()
        try:
            address = ipaddress.ip_address(host)
            if not public_ip(address):
                raise ValueError()
        except ipaddress.AddressValueError:
            raise ValueError()
        except ValueError:
            # A non-IP must be an ordinary fully qualified DNS hostname.
            if ":" in host or "." not in host or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")):
                raise ValueError()
            # Numeric hosts must not fall back to DNS after a private-IP rejection.
            if re.fullmatch(r"[0-9.]+",host):
                raise ValueError()
        netloc = f"[{host}]" if ":" in host else host
        if port != (443 if parts.scheme == "https" else 80):
            netloc += f":{port}"
        return urlunsplit((parts.scheme,netloc,parts.path or "/",parts.query,"")), host, port
    except (ValueError, UnicodeError):
        raise NetworkDenied("Разрешены публичные HTTP/HTTPS-сайты на портах 80 и 443, без логина и пароля") from None


def public_ip(address):
    address = ipaddress.ip_address(address)
    if address.version==6 and any(address in ipaddress.ip_network(prefix) for prefix in ("64:ff9b::/96","64:ff9b:1::/48")):
        return False  # NAT64 can translate an apparently global IPv6 into private IPv4.
    return address.is_global and not address.is_multicast and not getattr(address,"ipv4_mapped",None) and not getattr(address,"sixtofour",None) and not getattr(address,"teredo",None)


def public_addresses(host,port,resolver=socket.getaddrinfo,timeout=3):
    if not _DNS_SLOTS.acquire(blocking=False):
        raise NetworkDenied("Служба DNS занята; повторите проверку позже")
    answers = queue.Queue(maxsize=1)
    def resolve():
        try:
            answers.put((True,resolver(host,port,type=socket.SOCK_STREAM)))
        except Exception:
            answers.put((False,None))
        finally:
            _DNS_SLOTS.release()
    threading.Thread(target=resolve,daemon=True,name="site-dns").start()
    try:
        ok, rows = answers.get(timeout=timeout)
    except queue.Empty:
        raise NetworkDenied("Истекло время ожидания DNS") from None
    if not ok or not rows:
        raise NetworkDenied("Не удалось разрешить адрес сайта")
    addresses = []
    for row in rows:
        try:
            address = row[4][0]
            if not public_ip(address):
                raise NetworkDenied("Адрес ведёт в локальную, служебную или непубличную сеть")
            if address not in addresses:
                addresses.append(address)
        except (IndexError,TypeError,ValueError):
            raise NetworkDenied("DNS вернул непубличный или некорректный адрес") from None
    return addresses


def connect_ip(address,port,timeout):
    # No getaddrinfo/create_connection here: connect exactly to the checked IP.
    sock = socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET,socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((address,port))
        return sock
    except Exception:
        sock.close()
        raise


class PinnedConnection(http.client.HTTPConnection):
    def __init__(self,host,port,address,timeout,connector,secure):
        super().__init__(host,port,timeout=timeout)
        self.address,self.connector,self.secure = address,connector,secure

    def connect(self):
        raw = self.connector(self.address,self.port,self.timeout)
        if self.secure:
            try:
                self.sock = ssl.create_default_context().wrap_socket(raw,server_hostname=self.host)
            except Exception:
                raw.close()
                raise
        else:
            self.sock = raw


class PublicFetcher:
    def __init__(self,*,resolver=socket.getaddrinfo,connector=connect_ip,max_requests=40,max_bytes=12_000_000,seconds=75):
        self.resolver,self.connector = resolver,connector
        self.max_requests,self.max_bytes = max_requests,max_bytes
        self.deadline = time.monotonic()+seconds
        self.requests,self.connections,self.bytes,self.blocked = 0,0,0,0
        self.failures = 0

    def stats(self):
        return {"requests":self.requests,"connections":self.connections,"bytes":self.bytes,
                "blocked":self.blocked,"failures":self.failures,
                "max_requests":self.max_requests,"max_bytes":self.max_bytes}

    def fetch(self,url,method="GET",headers=None):
        try:
            return self._fetch(url,method,headers or {})
        except NetworkDenied:
            self.blocked += 1
            raise
        except Exception:
            self.failures += 1
            raise NetworkDenied("Сайт или ресурс недоступен; проверьте адрес, сеть и TLS-сертификат") from None

    def _fetch(self,url,method,headers):
        if method not in ("GET","HEAD"):
            raise NetworkDenied("Запросы изменения данных не выполняются")
        if self.requests >= self.max_requests or self.bytes >= self.max_bytes or time.monotonic() >= self.deadline:
            raise NetworkDenied("Достигнут лимит сетевых ресурсов проверки")
        self.requests += 1
        normalized,host,port = target_url(url)
        remaining = self.deadline-time.monotonic()
        addresses = public_addresses(host,port,self.resolver,timeout=max(.01,min(3,remaining)))
        timeout = max(.01,min(5,self.deadline-time.monotonic()))
        connection = PinnedConnection(host,port,addresses[0],timeout,self.connector,normalized.startswith("https:"))
        # No forwarding of cookies, auth, API keys, referer, or request bodies.
        outgoing = {key:value for key,value in headers.items() if key.lower() in ("accept","accept-language","user-agent")}
        outgoing.update({"Accept-Encoding":"identity","Connection":"close"})
        parts = urlsplit(normalized)
        path = urlunsplit(("","",parts.path,parts.query,""))
        try:
            connection.connect()
            self.connections += 1
            connection.request(method,path,headers=outgoing)
            response = connection.getresponse()
            if response.status == 101:
                raise NetworkDenied("Переключение протокола запрещено")
            # Bound each response, all responses, and wall time including streaming.
            cap = min(3_000_000,self.max_bytes-self.bytes)
            body = bytearray()
            while method != "HEAD":
                if time.monotonic() >= self.deadline:
                    raise NetworkDenied("Истекло время сетевой проверки")
                chunk = response.read1(min(65_536,cap-len(body)+1))
                self.bytes += len(chunk)
                body.extend(chunk)
                if len(body)>cap:
                    raise NetworkDenied("Ресурс превышает допустимый размер")
                if not chunk:
                    break
            encoding = response.getheader("Content-Encoding","").lower()
            if encoding and method != "HEAD":
                if encoding not in ("gzip","deflate","identity"):
                    raise NetworkDenied("Неподдерживаемое сжатие ресурса")
                if encoding != "identity":
                    decoder = zlib.decompressobj(31 if encoding=="gzip" else 15)
                    decoded = decoder.decompress(bytes(body),cap+1)
                    if len(decoded)>cap or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
                        raise NetworkDenied("Сжатый ресурс превышает лимит или повреждён")
                    # Count expanded content too, conservatively.
                    self.bytes += len(decoded)
                    if self.bytes>self.max_bytes:
                        raise NetworkDenied("Достигнут общий лимит данных")
                    body = decoded
            excluded = {"connection","transfer-encoding","content-length","content-encoding","set-cookie","proxy-authenticate","proxy-authorization","keep-alive","upgrade","trailer"}
            result_headers = {key.lower():value for key,value in response.getheaders() if key.lower() not in excluded}
            return response.status,result_headers,bytes(body)
        finally:
            connection.close()


class GuardedBrowser:
    def __init__(self,browser,fetcher):
        self.browser,self.fetcher = browser,fetcher
        self.redirects={}

    def new_page(self,**kwargs):
        page = self.browser.new_page(**kwargs,service_workers="block",accept_downloads=False)
        page.context.route("**/*",self.route)
        page.context.route_web_socket("**/*",self.block_websocket)
        page.on("popup",lambda popup:popup.close())
        page.on("dialog",lambda dialog:dialog.dismiss())
        return GuardedPage(page,self)

    def block_websocket(self,route):
        self.fetcher.blocked+=1
        route.close()

    def navigate(self,page,url,**options):
        for _ in range(6):
            self.redirects.pop(page,None)
            response=page.goto(url,**options)
            redirect=self.redirects.pop(page,None)
            if not redirect: return response
            url=redirect
        self.fetcher.blocked+=1
        raise NetworkDenied("Слишком много перенаправлений")

    def route(self,route):
        try:
            request = route.request
            status,headers,body = self.fetcher.fetch(request.url,request.method,request.headers)
            url=request.url
            for _ in range(6):
                if status not in (301,302,303,307,308) or not headers.get("location"): break
                url,_,_=target_url(urljoin(url,headers["location"]))
                if request.is_navigation_request() and request.frame==request.frame.page.main_frame:
                    # Playwright route handlers may not see native redirect hops.
                    # Never send Chromium a 3xx: navigate each document hop through
                    # the same guarded transport, preserving its actual final URL.
                    self.redirects[request.frame.page]=url
                    return route.fulfill(status=200,content_type="text/html",body="<html></html>")
                status,headers,body=self.fetcher.fetch(url,request.method,request.headers)
            else:
                raise NetworkDenied("Слишком много перенаправлений ресурса")
            route.fulfill(status=status,headers=headers,body=body)
        except Exception:
            self.fetcher.blocked+=1
            # Never continue/fetch on denial or expose request URLs in logs.
            try: route.abort("blockedbyclient")
            except Exception: pass

    def close(self):
        self.browser.close()


class GuardedPage:
    def __init__(self,page,browser):
        self.page,self.browser=page,browser

    def __getattr__(self,name):
        return getattr(self.page,name)

    def goto(self,url,**options):
        return self.browser.navigate(self.page,url,**options)
