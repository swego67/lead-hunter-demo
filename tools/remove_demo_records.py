"""Move explicitly fictional companies to trash after a verified backup.

No hard delete. Real company rows are not updated. A SQLite write reservation
excludes concurrent writers during the snapshot and the short atomic change.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platform_app.backups import create_backup, restore_backup
from platform_app.storage import Store, now


def remove_demo_records(directory, apply=False):
    directory = Path(directory).absolute()
    if directory.resolve() != directory:
        raise ValueError('Папка данных не должна быть ссылкой')
    database = directory / 'platform.sqlite3'
    if not database.is_file() or database.is_symlink():
        raise ValueError('Не найдена существующая база platform.sqlite3')
    with closing(sqlite3.connect(database, timeout=2)) as db:
        db.execute('BEGIN IMMEDIATE')
        rows = db.execute('SELECT id,payload,status,created_at,updated_at FROM companies ORDER BY id').fetchall()
        ids = [r[0] for r in rows if json.loads(r[1]).get('is_demo') is True]
        real = [r for r in rows if r[0] not in ids]
        trashed = {r[0] for r in db.execute("SELECT company_id FROM company_workspace WHERE lifecycle='trash'")}
        eligible = [cid for cid in ids if cid not in trashed]
        report = {'mode': 'apply' if apply else 'preview', 'demo_records': len(ids),
                  'real_records': len(real), 'eligible_records': len(eligible), 'moved_to_trash': 0}
        if not apply or not eligible:
            return report
        if db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('running','queued','stopping')").fetchone()[0]:
            raise ValueError('Сначала завершите задания. Изменения не выполнены')
        # Only the path is needed; do not initialize/migrate a user's Store.
        class Existing:
            path = database
        backup = create_backup(Existing(), directory / 'backups')
        archive = directory / 'backups' / backup['filename']
        with tempfile.TemporaryDirectory(prefix='lh-demo-check-', dir=directory.parent) as temporary:
            restored = Path(temporary) / 'restored'
            restore_backup(archive, restored)
            with closing(sqlite3.connect(restored / 'platform.sqlite3')) as copy:
                restored_rows = copy.execute('SELECT id,payload,status,created_at,updated_at FROM companies ORDER BY id').fetchall()
                if restored_rows != rows:
                    raise ValueError('Восстановленная копия не совпала. Очистка отменена')
        for cid in eligible:
            db.execute("INSERT INTO company_workspace(company_id,lifecycle) VALUES (?,'trash') "
                       "ON CONFLICT(company_id) DO UPDATE SET lifecycle='trash'", (cid,))
            Store.revoke_company_links(db, cid, now())
        if db.execute('SELECT id,payload,status,created_at,updated_at FROM companies ORDER BY id').fetchall() != rows:
            raise ValueError('Записи компаний изменились. Очистка отменена')
        db.commit()
        report.update(moved_to_trash=len(eligible), backup_filename=backup['filename'],
                      backup_restored=True, company_rows_unchanged=True)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--apply', action='store_true', help='Создать проверенный backup и убрать DEMO в корзину')
    args = parser.parse_args()
    print(json.dumps(remove_demo_records(args.data_dir, args.apply), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
