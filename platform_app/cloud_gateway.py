"""Shared AI transport: no provider credentials are distributed to installations."""
import http.client
import json
import re
import threading
import uuid
from urllib.parse import urlsplit

GATEWAY_ORIGIN='https://lead-hunter-demo-access.fast-lion-6483.chatgpt.site'
_LOCK=threading.Lock()


def exchange(method,path,payload=None,*,installation=None):
    from .cloud_messages import RateLimited, retry_seconds
    origin=urlsplit(GATEWAY_ORIGIN)
    if origin.scheme!='https' or origin.path or origin.query or origin.fragment or origin.username or origin.password:
        raise ValueError('Некорректное подключение общего ИИ')
    headers={'Accept':'application/json','Content-Type':'application/json'}
    if installation:
        headers.update({'Authorization':'Bearer '+installation['token'],'X-Lead-Hunter-Installation':installation['id']})
    connection=http.client.HTTPSConnection(origin.hostname,timeout=65)
    try:
        connection.request(method,path,body=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,headers=headers)
        response=connection.getresponse();raw=response.read(70001)
        if response.status==429:raise RateLimited(retry_seconds(response.getheader('retry-after')))
        if len(raw)>70000:raise ValueError('Ответ помощника превышает допустимый размер')
        try:value=json.loads(raw)
        except (ValueError,UnicodeDecodeError):raise ValueError('Общий ИИ сейчас недоступен. Повторите позже.') from None
        if response.status!=200 or not isinstance(value,dict) or value.get('ok') is not True:
            message=value.get('error') if isinstance(value,dict) else None
            raise ValueError(message if isinstance(message,str) and len(message)<=500 else 'Общий ИИ сейчас недоступен. Повторите позже.')
        return value
    except (OSError,http.client.HTTPException) as exc:
        raise ValueError('Нет соединения с общим ИИ. Проверьте интернет; ваши материалы сохранены.') from exc
    finally:connection.close()


def check():
    result=exchange('GET','/api/ai/health')
    if result.get('service')!='lead-hunter-shared-ai' or result.get('api_version')!=1 or result.get('available') is not True:
        raise ValueError('Общий помощник временно недоступен')
    return {'ok':True,'available':True,'reachable':True,'message':'Помощник доступен. Ключ на этом компьютере не требуется.'}


def installation(store):
    from .gis_secret import reveal,seal
    with _LOCK:
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT payload FROM preferences WHERE key='shared_ai_installation'").fetchone()
            value=json.loads(row[0]) if row else {'id':uuid.uuid4().hex}
            if not isinstance(value,dict) or not re.fullmatch('[a-f0-9]{32}',str(value.get('id',''))):
                raise ValueError('Подключение установки повреждено. Обратитесь в поддержку.')
            if not row:db.execute("INSERT INTO preferences VALUES ('shared_ai_installation',?)",(json.dumps(value),))
        if value.get('token'):
            try:return {'id':value['id'],'token':reveal(value['token'])}
            except (OSError,ValueError,RuntimeError):
                # Imported backups must register a new machine, never copy its identity.
                value={'id':uuid.uuid4().hex}
                with store.connect() as db:db.execute("UPDATE preferences SET payload=? WHERE key='shared_ai_installation'",(json.dumps(value),))
        registered=exchange('POST','/api/ai/enroll',{'installation_id':value['id']})
        token=registered.get('token')
        if registered.get('installation_id')!=value['id'] or not isinstance(token,str) or not re.fullmatch('[a-f0-9]{64}',token):
            raise ValueError('Не удалось подтвердить подключение этой установки')
        protected={'id':value['id'],'token':seal(token)}
        with store.connect() as db:db.execute("UPDATE preferences SET payload=? WHERE key='shared_ai_installation'",(json.dumps(protected),))
        return {'id':value['id'],'token':token}


def complete(store,task,input,operation_id=None):
    ident=installation(store)
    result=exchange('POST','/api/ai/generate',{'task':task,'input':input,'operation_id':operation_id or uuid.uuid4().hex},installation=ident)
    if not isinstance(result.get('result'),dict):raise ValueError('Не удалось прочитать ответ помощника')
    return result['result']
