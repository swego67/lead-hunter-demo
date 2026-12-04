"""Invitation-only pilot accounts. No desktop data or provider keys are imported."""
import hashlib
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager

LIFETIME=24*3600
MAX_ACTIVE_INVITES=7
def digest(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()

class Accounts:
    def __init__(self,root):
        self.root=root.resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'accounts.sqlite3'
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT NOT NULL,code_hash TEXT NOT NULL,enabled INTEGER NOT NULL,created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS invite_expirations(user_id TEXT PRIMARY KEY REFERENCES users(id),expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);''')
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()
    def invite(self,name,*,expires_hours=None):
        if not isinstance(name,str) or not name.strip() or len(name)>80:raise ValueError('Укажите имя до 80 символов')
        if expires_hours is not None and (type(expires_hours) is not int or not 1<=expires_hours<=720):
            raise ValueError('Укажите срок приглашения от 1 до 720 часов')
        uid=uuid.uuid4().hex;code=uid+'.'+secrets.token_urlsafe(32)
        invite={'id':uid,'name':name.strip(),'code':code}
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            now=int(time.time())
            count=db.execute('''SELECT count(*) FROM users u LEFT JOIN invite_expirations i ON i.user_id=u.id
                WHERE u.enabled=1 AND (i.expires IS NULL OR i.expires>?)''',(now,)).fetchone()[0]
            if count>=MAX_ACTIVE_INVITES:raise ValueError(f'В пилоте максимум {MAX_ACTIVE_INVITES} активных участников')
            code_hash=digest(code if expires_hours is None else 'timed:'+code)
            db.execute('INSERT INTO users VALUES (?,?,?,?,?)',(uid,invite['name'],code_hash,1,now))
            if expires_hours is not None:
                invite['expires']=now+expires_hours*3600
                db.execute('INSERT INTO invite_expirations VALUES (?,?)',(uid,invite['expires']))
        return invite
    def users(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('''SELECT u.id,u.name,u.created,i.expires,
                (u.enabled=1 AND (i.expires IS NULL OR i.expires>?)) AS enabled
                FROM users u LEFT JOIN invite_expirations i ON i.user_id=u.id ORDER BY u.created''',(int(time.time()),))]
    def login(self,code):
        if not isinstance(code,str) or not re.fullmatch(r'[a-f0-9]{32}\.[A-Za-z0-9_-]{43}',code):return None
        uid=code.split('.')[0]
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            now=int(time.time())
            row=db.execute('''SELECT u.id,u.name,u.code_hash,i.expires FROM users u
                LEFT JOIN invite_expirations i ON i.user_id=u.id
                WHERE u.id=? AND u.enabled=1 AND (i.expires IS NULL OR i.expires>?)''',(uid,now)).fetchone()
            if not row:return None
            # Older releases must reject temporary codes if the service rolls back.
            code_hash=digest(code if row['expires'] is None else 'timed:'+code)
            if not secrets.compare_digest(row['code_hash'],code_hash):return None
            token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32);expires=now+LIFETIME
            if row['expires'] is not None:expires=min(expires,row['expires'])
            db.execute('DELETE FROM sessions WHERE expires<=?',(now,))
            # Bounded concurrent sessions, newest three devices are retained.
            db.execute('DELETE FROM sessions WHERE token_hash IN (SELECT token_hash FROM sessions WHERE user_id=? ORDER BY expires DESC LIMIT -1 OFFSET 2)',(uid,))
            db.execute('INSERT INTO sessions VALUES (?,?,?,?)',(digest(token),uid,csrf,expires))
            return {'id':uid,'name':row['name'],'token':token,'csrf':csrf,'expires':expires}
    def session(self,token):
        if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):return None
        with self.connect() as db:
            now=int(time.time())
            row=db.execute('''SELECT u.id,u.name,s.csrf,s.expires FROM sessions s
                JOIN users u ON u.id=s.user_id LEFT JOIN invite_expirations i ON i.user_id=u.id
                WHERE s.token_hash=? AND s.expires>? AND u.enabled=1
                AND (i.expires IS NULL OR i.expires>?)''',(digest(token),now,now)).fetchone()
            return dict(row) if row else None
    def logout(self,token):
        with self.connect() as db:db.execute('DELETE FROM sessions WHERE token_hash=?',(digest(token),))
    def revoke(self,uid):
        with self.connect() as db:
            db.execute('UPDATE users SET enabled=0 WHERE id=?',(uid,));db.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
