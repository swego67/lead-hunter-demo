"""Bounded local backups. Restore only to a new directory; never overwrite data."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile
from contextlib import closing
from datetime import datetime, timezone

from .screenshots import NAME, safe_file

LIMIT = 64 * 1024 * 1024
MAX_FILES = 512


def database_check(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('База резервной копии повреждена')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'companies', 'jobs', 'demos', 'preferences', 'demo_versions'} <= tables:
            raise ValueError('Это не поддерживаемая база Lead Hunter')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('Связи записей резервной копии повреждены')


def create_backup(store, output_dir):
    """Caller holds Workspace.analysis_lock, excluding analysis and PNG cleanup."""
    output_dir = Path(output_dir).absolute()
    if output_dir.resolve() != output_dir:
        raise ValueError('Папка резервных копий перенаправлена')
    output_dir.mkdir(parents=True, exist_ok=True)
    directory = store.path.parent / 'analysis/screenshots'
    if directory.absolute().resolve() != directory.absolute():
        raise ValueError('Папка снимков перенаправлена')
    images = []
    for item in sorted(directory.glob('*.png')):
        path = safe_file(directory, item.name)
        if path is None:
            raise ValueError('Обнаружен неподдерживаемый файл снимка')
        images.append(path)
    if len(images) + 2 > MAX_FILES:
        raise ValueError('В копии допускается до 510 снимков')
    if store.path.stat().st_size + sum(p.stat().st_size for p in images) > LIMIT:
        raise ValueError('Размер данных превышает лимит копии 64 МиБ')
    with tempfile.TemporaryDirectory(prefix='lh-backup-') as temporary:
        database = Path(temporary) / 'platform.sqlite3'
        with closing(sqlite3.connect(store.path.resolve().as_uri() + '?mode=ro', uri=True)) as source:
            with closing(sqlite3.connect(database)) as target:
                deadline = time.monotonic() + 20
                def progress(status, remaining, total):
                    if time.monotonic() > deadline:
                        raise ValueError('База занята. Завершите изменения и повторите резервирование')
                source.backup(target, pages=256, progress=progress, sleep=0.1)
        database_check(database)
        files = [('platform.sqlite3', database)] + [('analysis/screenshots/' + p.name, p) for p in images]
        if sum(p.stat().st_size for _, p in files) > LIMIT:
            raise ValueError('Размер данных превышает лимит копии 64 МиБ')
        manifest = {'format': 'lead-hunter-backup', 'version': 1,
                    'created_at': datetime.now(timezone.utc).isoformat(), 'files': {}}
        archive = Path(temporary) / 'backup.zip'
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            for name, path in files:
                content = path.read_bytes()
                manifest['files'][name] = {'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest(),
                                         'mtime_ns': path.stat().st_mtime_ns}
                z.writestr(name, content)
            z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
        if archive.stat().st_size > LIMIT:
            raise ValueError('Размер архива превышает лимит 64 МиБ')
        name = 'lead-hunter-' + uuid.uuid4().hex + '.zip'
        destination = output_dir / name
        created = False
        try:
            with destination.open('xb') as output, archive.open('rb') as source:
                created = True
                shutil.copyfileobj(source, output)
        except Exception:
            if created:
                destination.unlink(missing_ok=True)
            raise
        return {'filename': name, 'bytes': destination.stat().st_size,
                'images': len(images), 'created_at': manifest['created_at']}


def restore_backup(archive, destination):
    """Validate all contents before creating a fresh workspace directory."""
    archive, destination = Path(archive), Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError('Для восстановления выберите новую, несуществующую папку')
    if destination.parent.resolve() != destination.parent:
        raise ValueError('Родительская папка перенаправлена')
    if archive.stat().st_size > LIMIT:
        raise ValueError('Архив превышает лимит 64 МиБ')
    with tempfile.TemporaryDirectory(prefix='lh-restore-', dir=destination.parent) as temporary:
        staged = Path(temporary) / 'workspace'
        staged.mkdir()
        try:
            with zipfile.ZipFile(archive) as z:
                entries = z.infolist()
                names = [i.filename for i in entries]
                if len(entries) > MAX_FILES or len(names) != len(set(names)) or sum(i.file_size for i in entries) > LIMIT:
                    raise ValueError('Недопустимый состав или размер архива')
                if 'manifest.json' not in names or z.getinfo('manifest.json').file_size > 200_000:
                    raise ValueError('Не найден поддерживаемый манифест копии')
                manifest = json.loads(z.read('manifest.json'))
                if not isinstance(manifest, dict) or manifest.get('format') != 'lead-hunter-backup' or manifest.get('version') != 1:
                    raise ValueError('Неизвестный формат резервной копии')
                files = manifest.get('files')
                if not isinstance(files, dict) or set(names) != set(files) | {'manifest.json'} or 'platform.sqlite3' not in files:
                    raise ValueError('Состав копии не совпадает с манифестом')
                for name, expected in files.items():
                    valid = name == 'platform.sqlite3' or name.startswith('analysis/screenshots/') and NAME.fullmatch(name.removeprefix('analysis/screenshots/'))
                    if not valid or not isinstance(expected, dict):
                        raise ValueError('Недопустимый путь в архиве')
                    info = z.getinfo(name)
                    if info.flag_bits & 1 or (info.external_attr >> 16) & 0o170000 == 0o120000:
                        raise ValueError('Ссылки и шифрование в копии не поддерживаются')
                    content = z.read(name)
                    if len(content) != expected.get('bytes') or hashlib.sha256(content).hexdigest() != expected.get('sha256'):
                        raise ValueError('Контрольная сумма копии не совпадает')
                    target = staged / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                    stamp = expected.get('mtime_ns')
                    if isinstance(stamp, int) and not isinstance(stamp, bool) and 0 <= stamp <= 9_000_000_000_000_000_000:
                        os.utime(target, ns=(stamp, stamp))
            database_check(staged / 'platform.sqlite3')
            # On Windows rename refuses an existing destination, including empty directories.
            if destination.exists():
                raise ValueError('Папка восстановления уже существует')
            os.rename(staged, destination)
        except (zipfile.BadZipFile, KeyError, TypeError, RuntimeError, json.JSONDecodeError, sqlite3.DatabaseError) as exc:
            raise ValueError('Повреждённая или неподдерживаемая резервная копия') from exc
    return {'directory': str(destination), 'files': len(files)}
