"""Explicit reset with a verified restore before any database rows are removed."""
from contextlib import closing
import json
import sqlite3
import tempfile
from pathlib import Path
from .backups import create_backup,restore_backup
def reset(store,payload):
    if not isinstance(payload,dict) or payload!={'confirmation':'СБРОСИТЬ'}:raise ValueError('Подтвердите сброс словом СБРОСИТЬ')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','stopping') LIMIT 1").fetchone():raise ValueError('Сначала завершите или остановите все задания')
        if db.execute("SELECT 1 FROM cloud_message_operations WHERE status IN ('queued','running') LIMIT 1").fetchone():raise ValueError('Дождитесь окончания генерации сообщения')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='outreach_campaigns'").fetchone() and db.execute("SELECT 1 FROM outreach_campaigns WHERE status IN ('queued','running') LIMIT 1").fetchone():raise ValueError('Сначала поставьте ИИ-подготовку по отрасли на паузу и дождитесь завершения текущей компании')
        if db.execute("SELECT 1 FROM hosted_demo_operations WHERE status='pending' LIMIT 1").fetchone():raise ValueError('Сначала проверьте незавершённые публикации демо, чтобы не потерять управление доступом')
        original=[tuple(r) for r in db.execute('SELECT id,record_key,payload FROM companies ORDER BY id')]
        backup=create_backup(store,store.path.parent/'backups')
        with tempfile.TemporaryDirectory(prefix='lh-reset-check-',dir=store.path.parent) as tmp:
            target=Path(tmp)/'restored';restore_backup(store.path.parent/'backups'/backup['filename'],target)
            with closing(sqlite3.connect(target/'platform.sqlite3')) as restored:
                if restored.execute('SELECT id,record_key,payload FROM companies ORDER BY id').fetchall()!=original:raise ValueError('Проверка резервной копии не пройдена. Сброс отменён')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hosted_demo_operations'").fetchone():
            from .hosted_demos import exchange,config
            for link in db.execute("SELECT token FROM hosted_demo_operations WHERE status='published'"):
                exchange(config(store),'DELETE','/api/demos/'+link[0])
        db.execute('PRAGMA defer_foreign_keys=ON')
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            # Names come from SQLite's schema, never from the HTTP payload.
            if table=='preferences':
                # Private service provisioning belongs to the installation,
                # not to the customer's removable working records.
                db.execute("DELETE FROM preferences WHERE key NOT IN ('groq_credentials','demo_host_credentials','shared_ai_installation')")
            else:
                escaped=table.replace('"','""');db.execute('DELETE FROM "'+escaped+'"')
    return {'ok':True,'backup_filename':backup['filename'],'removed_companies':len(original)}
