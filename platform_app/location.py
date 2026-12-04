"""Fixed-host location lookups. Network location is explicitly approximate."""
import http.client
import json
import math
import threading
import time
from urllib.parse import urlencode
_lock=threading.Lock()
_network=None
_visitors={}

def locate_ip(ip):
    """Approximate a verified public visitor IP, never the hosting PC's IP."""
    import ipaddress
    try:address=ipaddress.ip_address(ip)
    except ValueError:raise ValueError('Выберите свой город в виджете погоды')
    if not address.is_global:raise ValueError('Выберите свой город в виджете погоды')
    key=str(address)
    with _lock:
        cached=_visitors.get(key)
        if cached and time.monotonic()-cached[0]<3600:return cached[1]
    data=fetch('ipwho.is','/'+key)
    if data.get('success') is not True:raise ValueError('Определение по сети недоступно. Выберите город вручную.')
    lat,lon=data.get('latitude'),data.get('longitude');validate(lat,lon)
    result={'ok':True,'city':str(data.get('city') or data.get('region') or '')[:120],'lat':round(lat,3),'lon':round(lon,3),'source':'network'}
    with _lock:
        if len(_visitors)>=128:_visitors.pop(next(iter(_visitors)))
        _visitors[key]=(time.monotonic(),result)
    return result
def fetch(host,path):
    conn=http.client.HTTPSConnection(host,timeout=6)
    try:
        conn.request('GET',path,headers={'User-Agent':'LeadHunter/0.41.2 (local desktop weather)','Accept':'application/json'})
        r=conn.getresponse();data=r.read(128001)
        if r.status!=200 or len(data)>128000:raise ValueError('Сервис местоположения недоступен')
        return json.loads(data)
    except (OSError,http.client.HTTPException,ValueError) as e:raise ValueError('Не удалось определить местоположение. Можно уточнить его в настройках.') from e
    finally:conn.close()
def locate(lat=None,lon=None):
    global _network
    if lat is None and lon is None:
        with _lock:
            if _network and time.monotonic()-_network[0]<3600:return _network[1]
        d=fetch('ipwho.is','/');latitude,longitude=d.get('latitude'),d.get('longitude')
        if d.get('success') is not True:raise ValueError('Определение по сети недоступно')
        source='network';name=d.get('city') or d.get('region') or ''
    else:
        try:latitude,longitude=float(lat),float(lon)
        except (ValueError,TypeError):raise ValueError('Некорректные координаты')
        validate(latitude,longitude)
        d=fetch('nominatim.openstreetmap.org','/reverse?'+urlencode({'format':'jsonv2','lat':round(latitude,3),'lon':round(longitude,3),'zoom':10,'accept-language':'ru'}))
        address=d.get('address') or {};name=next((address[k] for k in ('city','town','village','municipality','county') if address.get(k)),'Моё местоположение');source='device'
    validate(latitude,longitude)
    if not isinstance(name,str):raise ValueError('Название населённого пункта не получено')
    result=dict(ok=True,city=name[:120],lat=round(latitude,3),lon=round(longitude,3),source=source)
    if source=='network':
        with _lock:_network=(time.monotonic(),result)
    return result
def validate(lat,lon):
    if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>bound for v,bound in ((lat,85),(lon,180))):raise ValueError('Некорректные координаты местоположения')

def search_city(name):
    if not isinstance(name,str) or not 2<=len(name.strip())<=100 or any(ord(c)<32 for c in name):raise ValueError('Введите название города от 2 до 100 символов')
    data=fetch('geocoding-api.open-meteo.com','/v1/search?'+urlencode({'name':name.strip(),'count':6,'language':'ru','format':'json'}))
    if not isinstance(data,dict) or data.get('results') is not None and not isinstance(data['results'],list):raise ValueError('Не удалось прочитать список городов')
    results=[]
    for row in (data.get('results') or [])[:6]:
        if not isinstance(row,dict) or not isinstance(row.get('name'),str):continue
        try:validate(row.get('latitude'),row.get('longitude'))
        except ValueError:continue
        parts=[row['name']]+[row[k] for k in ('admin1','country') if isinstance(row.get(k),str) and row[k]]
        results.append({'city':row['name'][:120],'label':' · '.join(dict.fromkeys(parts))[:300],'lat':row['latitude'],'lon':row['longitude']})
    return {'ok':True,'cities':results}
