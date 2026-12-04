"""Local portfolio, including attachments, inside the backed-up workspace database."""
import base64
import binascii
import hashlib
import json
import re
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from .domain import text
from .sales_workspace import SalesConflict, operation_id, stamp

FILE_LIMIT = 25 * 1024 * 1024
TOTAL_LIMIT = 40 * 1024 * 1024
KINDS = ('Сделанная работа', 'Макет', 'Шаблон', 'Дизайн-система')
SYSTEM_FOLDERS = frozenset(('demos','finished','layouts'))


def initialize(store):
    with store.connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS portfolio_items (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL,
            description TEXT NOT NULL, url TEXT NOT NULL, filename TEXT NOT NULL,
            content BLOB NOT NULL, digest TEXT NOT NULL, created_at TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0)''')

        columns={row[1] for row in db.execute('PRAGMA table_info(portfolio_items)')}
        if 'folder_id' not in columns:
            db.execute("ALTER TABLE portfolio_items ADD COLUMN folder_id TEXT NOT NULL DEFAULT 'finished'")
            db.execute("UPDATE portfolio_items SET folder_id='demos' WHERE kind IN ('Макет','Шаблон','Дизайн-система')")
        db.execute('''CREATE TABLE IF NOT EXISTS project_folders (
            id TEXT PRIMARY KEY, parent_id TEXT, title TEXT NOT NULL)''')
        if 'archived' not in {row[1] for row in db.execute('PRAGMA table_info(project_folders)')}:
            db.execute('ALTER TABLE project_folders ADD COLUMN archived INTEGER NOT NULL DEFAULT 0')
        db.execute("INSERT OR IGNORE INTO project_folders(id,parent_id,title) VALUES ('demos',NULL,'Демо')")
        db.execute("INSERT OR IGNORE INTO project_folders(id,parent_id,title) VALUES ('finished',NULL,'Готовые работы')")
        db.execute("INSERT OR IGNORE INTO project_folders(id,parent_id,title) VALUES ('layouts',NULL,'Макеты сайтов')")
        db.execute("""CREATE TABLE IF NOT EXISTS portfolio_demo_trash (
            company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS portfolio_demo_names (
            company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
            title TEXT NOT NULL
        )""")


def trashed_folders(db):
    return {row[0] for row in db.execute("""
        WITH RECURSIVE removed(id) AS (
            SELECT id FROM project_folders WHERE archived=1
            UNION
            SELECT folders.id FROM project_folders folders JOIN removed ON folders.parent_id=removed.id
        ) SELECT id FROM removed
    """)}


def require_active_folder(db,folder):
    if folder is None:return
    if not db.execute('SELECT 1 FROM project_folders WHERE id=?',(folder,)).fetchone():
        raise LookupError('Папка не найдена')
    if folder in trashed_folders(db):
        raise SalesConflict('Папка в корзине. Сначала восстановите её.')


def create_folder(store,payload):
    if set(payload)!={'id','parent_id','title'}:raise ValueError('Неверные поля папки')
    ident=operation_id(payload['id']);title=text(payload['title'],'Название папки',100,True)
    parent=payload['parent_id']
    if parent is not None and not isinstance(parent,str):raise ValueError('Неверная родительская папка')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT parent_id,title FROM project_folders WHERE id=?',(ident,)).fetchone()
        if old:
            if tuple(old)!=(parent,title):raise SalesConflict('ID папки уже использован')
        else:
            require_active_folder(db,parent)
            if db.execute('SELECT count(*) FROM project_folders').fetchone()[0]>=200:raise ValueError('Допускается до 200 папок')
            db.execute('INSERT INTO project_folders(id,parent_id,title) VALUES (?,?,?)',(ident,parent,title))
    return read(store)


def read(store):
    with store.connect() as db:
        db.execute('BEGIN')
        removed=trashed_folders(db)
        rows=[dict(row) for row in db.execute('SELECT id,title,kind,description,url,filename,length(content) size,created_at,archived,folder_id FROM portfolio_items ORDER BY created_at DESC,id')]
        folders=[dict(row) for row in db.execute('SELECT id,parent_id,title,archived FROM project_folders ORDER BY title')]
        demos=[] if 'demos' in removed else [{'company_id':row['company_id'],'version':row['version'],'title':row['title'],
                'company_name':json.loads(row['payload']).get('company',{}).get('name',''),
                'updated_at':row['created_at'],'archived':bool(row['archived'])} for row in db.execute("""
            SELECT v.company_id,v.version,v.payload,v.created_at,COALESCE(n.title,d.title) AS title,(t.company_id IS NOT NULL) AS archived
            FROM demo_versions v JOIN demos d ON d.company_id=v.company_id
            LEFT JOIN portfolio_demo_trash t ON t.company_id=v.company_id
            LEFT JOIN portfolio_demo_names n ON n.company_id=v.company_id
            WHERE v.version=(SELECT MAX(latest.version) FROM demo_versions latest WHERE latest.company_id=v.company_id)
            ORDER BY v.created_at DESC,v.company_id DESC""")]
    return {'ok':True,
        'items':[row for row in rows if not row['archived'] and row['folder_id'] not in removed],
        'folders':[row for row in folders if row['id'] not in removed],
        'demos':[row for row in demos if not row['archived']],
        'trash':{
            'demos':[row for row in demos if row['archived']],
            'items':[row for row in rows if row['archived'] and row['folder_id'] not in removed],
            'folders':[row for row in folders if row['archived'] and row['parent_id'] not in removed],
        }}


def add(store,payload,*,allow_renamed=False):
    if set(payload)-{'id','title','kind','description','url','filename','content','folder_id'} or not {'id','title','kind','description','url','filename','content'}<=set(payload):
        raise ValueError('Неверные поля работы портфолио')
    ident=operation_id(payload['id'])
    title=text(payload['title'],'Название',100,True)
    kind=payload['kind']
    if kind not in KINDS:raise ValueError('Выберите тип работы')
    description=text(payload['description'],'Описание',500)
    url=text(payload['url'],'Ссылка',2000)
    if url:
        try:
            parsed=urlsplit(url)
            valid=parsed.scheme=='https' and bool(parsed.hostname) and not parsed.username and not parsed.password and not re.search(r'[\x00-\x20\\]',url)
        except ValueError:valid=False
        if not valid:raise ValueError('Укажите публичную ссылку с https://')
    filename=text(payload['filename'],'Имя файла',180)
    if filename and (filename in ('.','..') or re.search(r'[/\\\x00-\x1f]',filename)):
        raise ValueError('Недопустимое имя файла')
    encoded=payload['content']
    if not isinstance(encoded,str) or len(encoded)>((FILE_LIMIT+2)//3)*4:
        raise ValueError('Размер файла — до 25 МБ')
    try:content=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Не удалось прочитать файл') from None
    if len(content)>FILE_LIMIT:raise ValueError('Размер файла — до 25 МБ')
    if bool(filename)!=bool(content):raise ValueError('Выберите непустой файл или сохраните работу без файла')
    digest=hashlib.sha256(content).hexdigest()
    folder=payload.get('folder_id','demos' if kind in ('Макет','Шаблон','Дизайн-система') else 'finished')
    if not isinstance(folder,str):raise ValueError('Выберите папку')
    values=(title,kind,description,url,filename,digest,folder)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        require_active_folder(db,folder)
        old=db.execute('SELECT title,kind,description,url,filename,digest,folder_id,archived FROM portfolio_items WHERE id=?',(ident,)).fetchone()
        if old:
            previous=tuple(old)[:-1]
            if allow_renamed:
                previous=previous[1:4]+previous[5:]
                values=values[1:4]+values[5:]
            if previous!=values:raise SalesConflict('ID работы уже использован для другого содержимого')
            if old['archived']:raise SalesConflict('Этот файл в корзине. Его можно восстановить.')
            return read(store)
        count,total=db.execute('SELECT count(*),coalesce(sum(length(content)),0) FROM portfolio_items').fetchone()
        if count>=200:raise ValueError('В портфолио допускается до 200 работ')
        if total+len(content)>TOTAL_LIMIT:raise ValueError('Файлы портфолио занимают 40 МБ. Сохраните новые материалы отдельной ссылкой.')
        db.execute('INSERT INTO portfolio_items (id,title,kind,description,url,filename,content,digest,created_at,archived,folder_id) VALUES (?,?,?,?,?,?,?,?,?,0,?)',(ident,title,kind,description,url,filename,content,digest,stamp(),folder))
    return read(store)


def archive(store,ident,payload):
    operation_id(ident)
    if set(payload)!={'archived'} or type(payload['archived']) is not bool:raise ValueError('Укажите действие с архивом')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT folder_id FROM portfolio_items WHERE id=?',(ident,)).fetchone()
        if not row:raise LookupError('Работа не найдена')
        require_active_folder(db,row['folder_id'])
        db.execute('UPDATE portfolio_items SET archived=? WHERE id=?',(int(payload['archived']),ident))
    return read(store)


def archive_folder(store,ident,payload):
    if ident not in SYSTEM_FOLDERS:operation_id(ident)
    if set(payload)!={'archived'} or type(payload['archived']) is not bool:raise ValueError('Укажите действие с папкой')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT parent_id FROM project_folders WHERE id=?',(ident,)).fetchone()
        if not row:raise LookupError('Папка не найдена')
        require_active_folder(db,row['parent_id'])
        db.execute('UPDATE project_folders SET archived=? WHERE id=?',(int(payload['archived']),ident))
    return read(store)


def archive_demo(store,company_id,payload):
    """Move the project's portfolio card; its saved versions and links belong to the company."""
    if type(company_id) is not int or not 1<=company_id<=9007199254740991:
        raise ValueError('Неверный номер демо')
    if set(payload)!={'archived'} or type(payload['archived']) is not bool:
        raise ValueError('Укажите действие с демо')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        require_active_folder(db,'demos')
        if not db.execute('SELECT 1 FROM demos WHERE company_id=?',(company_id,)).fetchone():
            raise LookupError('Демо не найдено')
        if payload['archived']:
            db.execute('INSERT OR IGNORE INTO portfolio_demo_trash(company_id) VALUES (?)',(company_id,))
        else:
            db.execute('DELETE FROM portfolio_demo_trash WHERE company_id=?',(company_id,))
    return read(store)


def rename(store,kind,ident,payload):
    if set(payload)!={'title'}:raise ValueError('Укажите новое название')
    title=text(payload['title'],'Название',100,True)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if kind=='folder':
            if ident not in SYSTEM_FOLDERS:operation_id(ident)
            require_active_folder(db,ident)
            db.execute('UPDATE project_folders SET title=? WHERE id=?',(title,ident))
        elif kind=='demo':
            require_active_folder(db,'demos')
            if not db.execute('SELECT 1 FROM demos WHERE company_id=?',(ident,)).fetchone():
                raise LookupError('Демо не найдено')
            if db.execute('SELECT 1 FROM portfolio_demo_trash WHERE company_id=?',(ident,)).fetchone():
                raise SalesConflict('Демо в корзине. Сначала восстановите его.')
            db.execute("""INSERT INTO portfolio_demo_names(company_id,title) VALUES (?,?)
                ON CONFLICT(company_id) DO UPDATE SET title=excluded.title""",(ident,title))
        else:
            operation_id(ident)
            row=db.execute('SELECT filename,folder_id,archived FROM portfolio_items WHERE id=?',(ident,)).fetchone()
            if not row:raise LookupError('Работа не найдена')
            require_active_folder(db,row['folder_id'])
            if row['archived']:raise SalesConflict('Файл в корзине. Сначала восстановите его.')
            filename=row['filename']
            if filename:
                if title in ('.','..') or re.search(r'[<>:"/\\|?*\x00-\x1f]',title):
                    raise ValueError('Недопустимое имя файла')
                extension='.lh.json' if filename.casefold().endswith('.lh.json') else PurePosixPath(filename).suffix
                filename=title if title.casefold().endswith(extension.casefold()) else title+extension
            db.execute('UPDATE portfolio_items SET title=?,filename=? WHERE id=?',(title,filename,ident))
    return read(store)


def attachment(store,ident):
    operation_id(ident)
    with store.connect() as db:
        db.execute('BEGIN')
        row=db.execute('SELECT filename,content,archived,folder_id FROM portfolio_items WHERE id=?',(ident,)).fetchone()
        if not row or not row['filename'] or row['archived'] or row['folder_id'] in trashed_folders(db):
            raise LookupError('Файл не найден')
        return row['filename'],bytes(row['content'])


def from_demo(store,payload):
    """Make a reusable copy of an immutable saved version."""
    if set(payload)!={'id','company_id','version','title'}:raise ValueError('Укажите сохранённую версию и название макета')
    cid,version=payload['company_id'],payload['version']
    if type(cid) is not int or cid<1 or type(version) is not int or version<1:
        raise ValueError('Выберите сохранённую версию')
    with store.connect() as db:
        row=db.execute('SELECT payload FROM demo_versions WHERE company_id=? AND version=?',(cid,version)).fetchone()
    if not row:raise LookupError('Версия сайта не найдена')
    saved=json.loads(row['payload'])
    config=saved['config']; company=saved['company']
    layout={'format':'lead-hunter-layout-v1','template':config['template'],
        'demo_theme':config.get('demo_theme','original'),'demo_accent':config.get('demo_accent',''),
        'language':config.get('language','ru')}
    if config.get('content_mode')=='html':
        from .demo_html import sanitize_html
        replacements=[(value,'{{'+key+'}}') for key,value in (
            ('name', company.get('name')),('address', config.get('address')),('phone', config.get('phone')),
            ('city',company.get('city')),('category',company.get('category'))
        ) if isinstance(value,str) and len(value.strip())>1]
        replacements.sort(key=lambda pair:len(pair[0]),reverse=True)
        placeholders=dict(replacements)
        pattern=re.compile(r'(?<!\w)(?:'+'|'.join(re.escape(value) for value in placeholders)+r')(?!\w)') if placeholders else None
        def neutralize(value):
            if pattern:value=pattern.sub(lambda match:placeholders[match[0]],value)
            return re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}', '', value)
        layout['html']=sanitize_html(config['custom_html'],transform_text=neutralize)['html']
    raw=json.dumps(layout,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if len(raw)>600_000:raise ValueError('Макет слишком большой для копирования')
    return add(store,{'id':payload['id'],'title':payload['title'],'kind':'Макет','description':'',
        'url':'','filename':'layout.lh.json','content':base64.b64encode(raw).decode('ascii'),'folder_id':'layouts'},allow_renamed=True)
