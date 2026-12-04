"""Owner-only credential setup. Never distribute this tool or keys with the app."""
import argparse
import getpass
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from platform_app.storage import Store
from platform_app.cloud_messages import save_key


def main():
    parser=argparse.ArgumentParser(description='Настройка внутреннего ИИ-помощника владельцем')
    parser.add_argument('--data-dir',type=Path,required=True)
    args=parser.parse_args();path=(args.data_dir/'platform.sqlite3').resolve()
    if not path.is_file():raise SystemExit('Рабочая база не найдена. Сначала запустите приложение.')
    if input('Аккаунт Free без подключённого биллинга? [yes/no]: ').strip().lower()!='yes':raise SystemExit('Настройка отменена. Платный режим не подключается.')
    key=getpass.getpass('Ключ: ').strip()
    store=Store.__new__(Store);store.path=path
    save_key(store,{'key':key,'confirm_free':True})
    print('Подключение сохранено через Windows DPAPI. Значение ключа не выводится.')


if __name__=='__main__':main()
