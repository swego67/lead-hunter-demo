"""Managed PNGs only. Tombstones hide deleted media without changing measurements."""
import hashlib
import json
import re
import time
from datetime import datetime,timezone
from pathlib import Path

NAME=re.compile(r'[a-f0-9]{32}-(desktop|mobile)\.png\Z')


def safe_file(directory,name):
    directory=Path(directory).absolute()
    if not isinstance(name,str) or not NAME.fullmatch(name) or directory.resolve()!=directory:
        return None
    path=directory/name
    if path.is_symlink() or path.resolve()!=path or not path.is_file():return None
    return path


def visible_analysis(db,analysis,directory):
    if not isinstance(analysis,dict):return analysis
    visible={};removed={}
    for kind,name in (analysis.get('screenshots') or {}).items():
        row=db.execute('SELECT deleted_at FROM screenshot_deletions WHERE filename=?',(name,)).fetchone() if isinstance(name,str) else None
        if row or safe_file(directory,name) is None:
            removed[kind]={'filename':name,'deleted_at':row['deleted_at'] if row else None}
        else:visible[kind]=name
    if not removed:return analysis
    return {**analysis,'screenshots':visible,'screenshots_removed':removed}


class Screenshots:
    def __init__(self,store):
        self.store=store
        self.directory=store.path.parent/'analysis/screenshots'

    def references(self,db,company_id=None):
        references=set()
        for table in ('companies','site_analyses','jobs'):
            for row in db.execute(f'SELECT * FROM {table}'):
                payload=json.loads(row['payload'])
                owner=row['id'] if table=='companies' else row['company_id'] if table=='site_analyses' else payload.get('company_id')
                if company_id is not None and owner!=company_id:continue
                analysis=payload.get('analysis',{}) if table=='companies' else payload
                references.update(name for name in (analysis.get('screenshots') or {}).values() if isinstance(name,str) and NAME.fullmatch(name))
        return references

    def selection(self,scope,company_id=None):
        if scope not in ('company','older','orphans','all'):raise ValueError('Неизвестный режим очистки')
        if self.directory.absolute().resolve()!=self.directory.absolute():
            raise ValueError('Каталог снимков перенаправлен; очистка недоступна')
        with self.store.connect() as db:
            refs=self.references(db,company_id if scope=='company' else None)
            deleted={r[0] for r in db.execute('SELECT filename FROM screenshot_deletions')}
        items=[]
        for candidate in self.directory.glob('*.png'):
            path=safe_file(self.directory,candidate.name)
            if path is None:continue
            stat=path.stat()
            selected=(scope=='all' or scope=='company' and path.name in refs or scope=='older' and stat.st_mtime<time.time()-30*86400
                      or scope=='orphans' and (path.name not in refs or path.name in deleted))
            if selected:items.append((path.name,stat.st_size,stat.st_mtime_ns))
        items.sort()
        token=hashlib.sha256(json.dumps([scope,company_id,items]).encode()).hexdigest()
        return items,{'count':len(items),'bytes':sum(item[1] for item in items),'token':token}

    def summary(self,company_id=None):
        if company_id is not None:return self.selection('company',company_id)[1]
        return {scope:self.selection(scope)[1] for scope in ('all','older','orphans')}

    def delete(self,scope,expected_token,company_id=None):
        items,summary=self.selection(scope,company_id)
        if not isinstance(expected_token,str) or expected_token!=summary['token']:
            raise ValueError('Состав снимков изменился. Обновите экран и повторите очистку')
        timestamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
        # Deny reads before unlinking; a failed unlink remains hidden and retryable.
        with self.store.connect() as db:
            db.executemany('INSERT OR IGNORE INTO screenshot_deletions(filename,deleted_at) VALUES (?,?)',[(name,timestamp) for name,_,_ in items])
        removed=0;failed=0
        for name,_,_ in items:
            path=safe_file(self.directory,name)
            if path is None:continue
            try:path.unlink();removed+=1
            except OSError:failed+=1
        return {'removed':removed,'failed':failed,'hidden':len(items)}

    def read(self,name):
        with self.store.connect() as db:
            deleted=db.execute('SELECT 1 FROM screenshot_deletions WHERE filename=?',(name,)).fetchone()
        path=safe_file(self.directory,name)
        if deleted or path is None:raise LookupError('Снимок удалён или недоступен')
        return path.read_bytes()
