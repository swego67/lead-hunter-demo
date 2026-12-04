"""Explicit invitation-only server pilot, separate from the desktop launcher."""
import argparse
import asyncio
import hashlib
import base64
import http.client
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import subprocess
import shutil
import sys
import time

from aiohttp import web
from platform_app.server_auth import Accounts
from platform_app.server_gateway import Gateway

ROOT=Path(__file__).resolve().parent

async def heartbeat_loop(register,interval=30):
    """Drain an in-flight registration before a reconnect may publish a new URL."""
    while True:
        work=asyncio.create_task(asyncio.to_thread(register))
        try:await asyncio.shield(work)
        except asyncio.CancelledError:
            try:await work
            except Exception:pass
            raise
        except Exception:logging.warning('Bridge registration unavailable')
        await asyncio.sleep(interval)

async def connection_watchdog(probe,failed,*,interval=20,threshold=3):
    """Detect a hung upstream even when its SSH process is still alive."""
    misses=0
    while not failed.is_set():
        await asyncio.sleep(interval)
        try:healthy=await asyncio.to_thread(probe)
        except Exception:healthy=False
        misses=0 if healthy else misses+1
        if misses>=threshold:
            logging.error('Public health probe failed %s times; reconnecting',misses)
            failed.set()

async def serve(args):
    root=args.data_dir.resolve();root.mkdir(parents=True,exist_ok=True)
    if root==ROOT/'data' or root==ROOT:raise ValueError('Укажите отдельную папку серверного пилота')
    logdir=root/'logs';logdir.mkdir(exist_ok=True)
    if not logging.getLogger().handlers:logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(name)s: %(message)s',handlers=[RotatingFileHandler(logdir/'server.log',maxBytes=1_000_000,backupCount=3,encoding='utf-8')])
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(ROOT/'.browsers'))
    tunnel=None;origin=args.origin;runner=None;failed=asyncio.Event();closing=asyncio.Event();background=[]
    (root/'stop.request').unlink(missing_ok=True)
    try:
        if args.share and args.tunnel=='cloudflare':
            executable=ROOT/'.runtime/server-tools/cloudflared.exe'
            if not executable.is_file():raise ValueError('Сначала установите проверенный cloudflared: см. docs/SERVER_MODE.md')
            if hashlib.sha256(executable.read_bytes()).hexdigest()!='555b46c85582461d189cac30d14ad05480d612613801be9f110b8ce08c5b2113':raise ValueError('Контрольная сумма cloudflared не совпадает с проверенным релизом 2026.11.2')
            tunnel=await asyncio.create_subprocess_exec(str(executable),'tunnel','--url',f'http://127.0.0.1:{args.port}','--no-autoupdate','--protocol','http2',stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            deadline=time.monotonic()+60
            while time.monotonic()<deadline:
                line=await asyncio.wait_for(tunnel.stdout.readline(),timeout=60)
                if not line:raise RuntimeError('Туннель завершился до выдачи адреса')
                found=re.search(rb'https://[a-z0-9]+(?:-[a-z0-9]+){2,}\.trycloudflare\.com',line)
                if found:origin=found[0].decode();break
            if not origin:raise RuntimeError('Не получен HTTPS адрес')
        elif args.share:
            ssh=shutil.which('ssh');scan=shutil.which('ssh-keyscan')
            if not ssh or not scan:raise ValueError('Установите компонент Windows OpenSSH Client')
            known=ROOT/'.runtime/server-tools/known_hosts';known.parent.mkdir(parents=True,exist_ok=True)
            # Reuse only the pinned key. OpenSSH still checks it on every
            # connection; a temporary keyscan outage must not block recovery.
            cached=known.read_bytes() if known.is_file() else b''
            line=next((line for line in cached.splitlines() if line.startswith(b'localhost.run ssh-ed25519 ')),b'')
            if not line:
                key=await asyncio.to_thread(subprocess.run,[scan,'-T','10','-t','ed25519','localhost.run'],capture_output=True,timeout=15,check=True)
                line=next((line for line in key.stdout.splitlines() if line.startswith(b'localhost.run ssh-ed25519 ')),b'')
            parts=line.split()
            fingerprint=base64.b64encode(hashlib.sha256(base64.b64decode(parts[2])).digest()).decode().rstrip('=') if len(parts)==3 else ''
            if fingerprint!='pG6qrBxubYfWa1Zadu/V0NUgjEDiBds/7e2xzte/QNM':raise ValueError('SSH fingerprint localhost.run не совпадает с опубликованным')
            known.write_bytes(line+b'\n')
            options=['-T','-o','BatchMode=yes','-o','ConnectTimeout=15','-o','ServerAliveInterval=30','-o','ServerAliveCountMax=3','-o','ExitOnForwardFailure=yes','-o','IdentityAgent=none','-o','IdentitiesOnly=yes','-o','PreferredAuthentications=none','-o','PubkeyAuthentication=no','-o','PasswordAuthentication=no','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile="'+known.as_posix()+'"','-R',f'80:127.0.0.1:{args.port}','nokey@localhost.run','--','--output','json']
            options.append('--inject-http-proxy-headers')
            # Keep stdin open for the remote command. A hidden Windows service
            # inherits EOF otherwise, which can close the free SSH session.
            tunnel=await asyncio.create_subprocess_exec(ssh,*options,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                line=await asyncio.wait_for(tunnel.stdout.readline(),timeout=45)
                if not line:raise RuntimeError('SSH-туннель завершился до выдачи адреса')
                found=re.search(rb'https://[a-z0-9-]+(?:\.app)?\.lhr\.life',line)
                if found:origin=found[0].decode();break
            if not origin:raise RuntimeError('Не получен HTTPS адрес localhost.run')
        if not origin:raise ValueError('Укажите --origin https://... или --share')
        tunnel_origin=origin;bridge=None;bridge_path=root/'bridge.json'
        if bridge_path.is_file():
            from platform_app.gis_secret import reveal
            from urllib.parse import urlsplit
            bridge=json.loads(bridge_path.read_text(encoding='utf-8'));public=urlsplit(bridge['site'])
            if public.scheme!='https' or not public.hostname.endswith('.chatgpt.site') or public.path or public.query or public.fragment or public.username or public.password:raise ValueError('Неверный постоянный адрес сервиса')
            bridge['key']=reveal(bridge['key']);origin=bridge['site']
            if bridge.get('sites_service'):bridge['sites_service']=reveal(bridge['sites_service'])
        gateway=Gateway(root,origin,allow_http=args.local_test,proxy_kind=args.tunnel,ingress_origin=tunnel_origin if bridge else None,bridge_key=bridge['key'] if bridge else None)
        runner=web.AppRunner(gateway.app,access_log=None,shutdown_timeout=10)
        await runner.setup();site=web.TCPSite(runner,'127.0.0.1',args.port);await site.start()
        ready={'url':origin,'login':origin+'/server/login','tunnel':tunnel_origin,'pid':os.getpid(),'port':args.port,'started':int(time.time())}
        (root/'running.json').write_text(json.dumps(ready,indent=2),encoding='utf-8')
        print(json.dumps({'ready':True,**ready}),flush=True)
        if bridge:
            def register_backend():
                if closing.is_set():return
                from urllib.parse import urlsplit
                connection=http.client.HTTPSConnection(urlsplit(bridge['site']).hostname,timeout=12)
                try:
                    headers={'Content-Type':'application/json','Authorization':'Bearer '+bridge['key']}
                    if bridge.get('sites_service'):headers['OAI-Sites-Authorization']='Bearer '+bridge['sites_service']
                    connection.request('POST','/_bridge/register',body=json.dumps({'origin':tunnel_origin}),headers=headers)
                    response=connection.getresponse();response.read(4096)
                    if response.status!=200:logging.warning('Bridge registration status %s',response.status)
                finally:connection.close()
            background.append(asyncio.create_task(heartbeat_loop(register_backend)))
            def probe_public():
                from urllib.parse import urlsplit
                conn=http.client.HTTPSConnection(urlsplit(origin).hostname,timeout=8)
                try:
                    conn.request('GET','/server/health',headers={'User-Agent':'Mozilla/5.0 LeadHunter-Health/1.0','Accept':'application/json','Cache-Control':'no-cache'})
                    response=conn.getresponse();raw=response.read(4096)
                    return response.status==200 and json.loads(raw).get('mode')=='pilot'
                finally:conn.close()
            background.append(asyncio.create_task(connection_watchdog(probe_public,failed)))
        if tunnel:
            async def monitor():
                nonlocal tunnel_origin
                while True:
                    line=await tunnel.stdout.readline()
                    if not line:break
                    # The free SSH provider can rotate a domain mid-session.
                    if args.tunnel=='localhost-run':
                        match=re.search(rb'https://[a-z0-9-]+(?:\.app)?\.lhr\.life',line)
                        if match and match[0].decode()!=tunnel_origin:
                            new=match[0].decode();tunnel_origin=new;gateway.host=new.removeprefix('https://')
                            if not bridge:
                                gateway.origin=new
                                for uid,worker in gateway.workers.items():worker.server.workspace.demo_reader.public_origin=new+'/shared/'+uid
                                ready.update(url=new,login=new+'/server/login')
                            ready['tunnel']=new;(root/'running.json').write_text(json.dumps(ready,indent=2),encoding='utf-8')
                if not closing.is_set():
                    logging.error('Public tunnel exited (code %s)',await tunnel.wait());failed.set()
            background.append(asyncio.create_task(monitor()))
        while not (root/'stop.request').exists() and not failed.is_set():await asyncio.sleep(1)
        requested=(root/'stop.request').exists()
        (root/'stop.request').unlink(missing_ok=True)
        return requested
    finally:
        closing.set()
        for task in background:task.cancel()
        await asyncio.gather(*background,return_exceptions=True)
        if runner:await runner.cleanup()
        if tunnel and tunnel.returncode is None:tunnel.terminate();await tunnel.wait()
        (root/'running.json').unlink(missing_ok=True)

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description='Lead Hunter · приглашения и серверный пилот')
    parser.add_argument('--data-dir',type=Path,default=ROOT/'data/server-mode')
    parser.add_argument('--invite',metavar='NAME');parser.add_argument('--revoke',metavar='USER_ID');parser.add_argument('--list',action='store_true')
    parser.add_argument('--expires-hours',type=int,metavar='HOURS',help='Срок действия нового приглашения с момента выдачи')
    parser.add_argument('--share',action='store_true');parser.add_argument('--tunnel',choices=('cloudflare','localhost-run'),default='localhost-run');parser.add_argument('--origin');parser.add_argument('--local-test',action='store_true');parser.add_argument('--port',type=int,default=8790)
    args=parser.parse_args()
    if args.expires_hours is not None and (not args.invite or not 1<=args.expires_hours<=720):
        parser.error('--expires-hours принимает от 1 до 720 часов вместе с --invite')
    accounts=Accounts(args.data_dir)
    if args.invite:print(json.dumps(accounts.invite(args.invite,expires_hours=args.expires_hours),ensure_ascii=False));return
    if args.revoke:accounts.revoke(args.revoke);return
    if args.list:print(json.dumps(accounts.users(),ensure_ascii=False));return
    # OS-held lock prevents duplicate supervisors, including reconnect windows.
    args.data_dir.mkdir(parents=True,exist_ok=True)
    import msvcrt
    with (args.data_dir/'service.lock').open('a+b') as handle:
        if handle.tell()==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('Серверный пилот уже запущен')
        status=args.data_dir/'service.json';status.write_text(json.dumps({'pid':os.getpid()}),encoding='utf-8')
        async def supervise():
            delay=5
            while True:
                began=time.monotonic()
                try:
                    if await serve(args):return
                except Exception:logging.exception('Pilot connection failed')
                if not args.share:return
                if time.monotonic()-began>60:delay=5
                for _ in range(delay):
                    if (args.data_dir/'stop.request').exists():
                        (args.data_dir/'stop.request').unlink(missing_ok=True);return
                    await asyncio.sleep(1)
                delay=min(delay*2,60)
        try:asyncio.run(supervise())
        finally:status.unlink(missing_ok=True)

if __name__=='__main__':main()
