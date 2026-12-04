"""Private desktop backend; parent controls its lifetime through stdin, not HTTP."""
import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import ssl
import sys
import threading


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stdin.reconfigure(encoding='utf-8')
    if sys.argv[1:]==['--check-tls']:
        # Offline release preflight: no database, HTTP server or outbound request.
        context=ssl.create_default_context()
        if context.verify_mode!=ssl.CERT_REQUIRED or not context.check_hostname:
            raise RuntimeError('TLS certificate verification is required')
        print(json.dumps({'tls_context':True,'certificate_required':True,'check_hostname':True,'network_requests':0}))
        return
    if '--site-worker' in sys.argv:
        from platform_app.site_worker import main as worker
        return worker()
    parser=argparse.ArgumentParser(description='Lead Hunter Desktop backend')
    parser.add_argument('--data-dir',required=True,type=Path)
    args=parser.parse_args()
    directory=args.data_dir.absolute()
    if not directory.is_absolute() or directory.is_symlink():raise ValueError('Неверная папка данных')
    directory.mkdir(parents=True,exist_ok=True)
    startup=json.loads(sys.stdin.readline(2048))
    token=startup.get('token') if isinstance(startup,dict) else None
    if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{64}',token):raise ValueError('Неверная сессия')
    browser=Path(__file__).resolve().parent/'.browsers'
    if browser.is_dir():os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(browser)
    (directory/'logs').mkdir(exist_ok=True)
    handler=RotatingFileHandler(directory/'logs'/'desktop-backend.log',maxBytes=1_000_000,backupCount=3,encoding='utf-8')
    logging.basicConfig(handlers=[handler],level=logging.INFO)
    from platform_app.server import create_server
    server=create_server(directory/'platform.sqlite3',desktop_token=token)
    # Only process-to-process stdout; never write the session token to disk/logs.
    print(json.dumps({'ready':True,'origin':server.workspace.base_url,'pid':os.getpid()}),flush=True)
    def control():
        for line in sys.stdin:
            if line.strip()=='shutdown':break
        server.shutdown()
    threading.Thread(target=control,daemon=True,name='desktop-parent').start()
    try:server.serve_forever(poll_interval=.1)
    finally:
        server.server_close()
        server.workspace.close()


if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
