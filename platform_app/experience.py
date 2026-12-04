"""Small durable application preferences; no account or credential storage."""
import json
import math
from urllib.parse import urlsplit

DEFAULTS={'weather':True,'clock':True,'city':'','lat':None,'lon':None,'location_source':'network','support_url':'','hosting_url':''}
def load(store):
    with store.connect() as db:
        row=db.execute("SELECT payload FROM preferences WHERE key='experience'").fetchone()
    result={**DEFAULTS,**(json.loads(row[0]) if row else {})}
    if not result['hosting_url']:
        with store.connect() as db:host=db.execute("SELECT payload FROM preferences WHERE key='demo_host_credentials'").fetchone()
        if host:result['hosting_url']=json.loads(host[0]).get('url','')
    return result
def save(store,value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULTS):raise ValueError('Некорректные настройки приложения')
    for key in ('weather','clock'):
        if type(value[key]) is not bool:raise ValueError('Проверьте переключатели виджетов')
    if not isinstance(value['city'],str) or len(value['city'])>120 or value['location_source'] not in ('network','device','saved'):raise ValueError('Проверьте местоположение')
    if (value['lat'] is None)!=(value['lon'] is None):raise ValueError('Укажите обе координаты')
    if value['lat'] is not None:
        for key,bound in [('lat',85),('lon',180)]:
            v=value[key]
            if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>bound:raise ValueError('Некорректные координаты')
    for key in ('support_url','hosting_url'):
        url=value[key]
        if not isinstance(url,str) or len(url)>1000:raise ValueError('Некорректный адрес сервиса')
        if url:
            from .outbound import target_url
            target_url(url)
            parsed=urlsplit(url)
            if parsed.scheme!='https' or parsed.query or parsed.fragment:raise ValueError('Нужен HTTPS-адрес без параметров')
    with store.connect() as db:
        db.execute("INSERT INTO preferences VALUES ('experience',?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload",(json.dumps(value,ensure_ascii=False),))
    return value
