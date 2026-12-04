"""User-triggered, resumable OSM search. One SQLite, no geocoder or site crawling."""
import hashlib
import http.client
import json
import logging
import math
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit

from .domain import prepare_company, text, website_url, classify
from .version import VERSION
from .sales_workspace import SalesConflict, operation_id, stamp
from .prospect_scoring import assess_prospect, source_contacts, OFFSETS
from .osm_transport import CancellableSocket, RequestCancelled, RequestDeadline, system_proxy, proxy_status
from .source_quality import summarize
from .gis_places import fetch as gis_fetch, PlacesError

CITIES = [
    {'id':'krasnodar','name':'Краснодар','lat':45.0355,'lon':38.9753},
    {'id':'sochi','name':'Сочи','lat':43.5855,'lon':39.7231},
    {'id':'moscow','name':'Москва','lat':55.7558,'lon':37.6173},
    {'id':'kazan','name':'Казань','lat':55.7961,'lon':49.1064},
    {'id':'petersburg','name':'Санкт-Петербург','lat':59.9386,'lon':30.3141},
    {'id':'rostov','name':'Ростов-на-Дону','lat':47.2225,'lon':39.7187},
    {'id':'ekaterinburg','name':'Екатеринбург','lat':56.8389,'lon':60.6057},
    {'id':'novosibirsk','name':'Новосибирск','lat':55.0302,'lon':82.9204},
    {'id':'nizhny','name':'Нижний Новгород','lat':56.3269,'lon':44.0059},
    {'id':'samara','name':'Самара','lat':53.1959,'lon':50.1002},
    {'id':'ufa','name':'Уфа','lat':54.7388,'lon':55.9721},
    {'id':'perm','name':'Пермь','lat':58.0105,'lon':56.2502},
    {'id':'voronezh','name':'Воронеж','lat':51.6608,'lon':39.2003},
    {'id':'volgograd','name':'Волгоград','lat':48.7080,'lon':44.5133},
    {'id':'tyumen','name':'Тюмень','lat':57.1522,'lon':65.5272},
    {'id':'chelyabinsk','name':'Челябинск','lat':55.1644,'lon':61.4368},
    {'id':'omsk','name':'Омск','lat':54.9885,'lon':73.3242},
    {'id':'krasnoyarsk','name':'Красноярск','lat':56.0153,'lon':92.8932},
    {'id':'kaliningrad','name':'Калининград','lat':54.7104,'lon':20.4522},
    {'id':'vladivostok','name':'Владивосток','lat':43.1155,'lon':131.8855},
]
# Only these server-owned tags enter the query. Custom category means an explicit
# choice of an OSM tag below, not interpolating user text into Overpass QL.
CATEGORIES = [
    {'id':'beauty','name':'Салон красоты','group':'Красота','tag':'["shop"="beauty"]'},
    {'id':'hair','name':'Парикмахерская','group':'Красота','tag':'["shop"="hairdresser"]'},
    {'id':'tattoo','name':'Тату','group':'Красота','tag':'["shop"="tattoo"]'},
    {'id':'cafe','name':'Кафе','group':'Еда и напитки','tag':'["amenity"="cafe"]'},
    {'id':'restaurant','name':'Ресторан','group':'Еда и напитки','tag':'["amenity"="restaurant"]'},
    {'id':'dentist','name':'Стоматология','group':'Медицина','tag':'["amenity"="dentist"]'},
    {'id':'clinic','name':'Клиника','group':'Медицина','tag':'["amenity"="clinic"]'},
    {'id':'vet','name':'Ветклиника','group':'Животные','tag':'["amenity"="veterinary"]'},
    {'id':'car','name':'Автосервис','group':'Авто','tag':'["shop"="car_repair"]'},
    {'id':'fitness','name':'Фитнес','group':'Спорт','tag':'["leisure"="fitness_centre"]'},
    {'id':'school','name':'Школа','group':'Обучение','tag':'["amenity"="school"]'},
    {'id':'hotel','name':'Гостиница','group':'Туризм','tag':'["tourism"="hotel"]'},
    {'id':'flowers','name':'Цветы','group':'Магазины','tag':'["shop"="florist"]'},
    {'id':'cosmetics','name':'Косметика','group':'Красота','tag':'["shop"="cosmetics"]'},
    {'id':'bakery','name':'Пекарня','group':'Еда и напитки','tag':'["shop"="bakery"]'},
    {'id':'fast_food','name':'Быстрое питание','group':'Еда и напитки','tag':'["amenity"="fast_food"]'},
    {'id':'bar','name':'Бар','group':'Еда и напитки','tag':'["amenity"="bar"]'},
    {'id':'pub','name':'Паб','group':'Еда и напитки','tag':'["amenity"="pub"]'},
    {'id':'confectionery','name':'Кондитерская','group':'Еда и напитки','tag':'["shop"="confectionery"]'},
    {'id':'doctors','name':'Врачебный кабинет','group':'Медицина','tag':'["amenity"="doctors"]'},
    {'id':'pharmacy','name':'Аптека','group':'Медицина','tag':'["amenity"="pharmacy"]'},
    {'id':'optician','name':'Оптика','group':'Медицина','tag':'["shop"="optician"]'},
    {'id':'pet','name':'Зоомагазин','group':'Животные','tag':'["shop"="pet"]'},
    {'id':'car_wash','name':'Автомойка','group':'Авто','tag':'["amenity"="car_wash"]'},
    {'id':'tyres','name':'Шины и шиномонтаж','group':'Авто','tag':'["shop"="tyres"]'},
    {'id':'car_parts','name':'Автозапчасти','group':'Авто','tag':'["shop"="car_parts"]'},
    {'id':'sports','name':'Спортивный магазин','group':'Спорт','tag':'["shop"="sports"]'},
    {'id':'kindergarten','name':'Детский сад','group':'Обучение','tag':'["amenity"="kindergarten"]'},
    {'id':'language','name':'Языковая школа','group':'Обучение','tag':'["amenity"="language_school"]'},
    {'id':'driving','name':'Автошкола','group':'Обучение','tag':'["amenity"="driving_school"]'},
    {'id':'guest_house','name':'Гостевой дом','group':'Туризм','tag':'["tourism"="guest_house"]'},
    {'id':'hostel','name':'Хостел','group':'Туризм','tag':'["tourism"="hostel"]'},
    {'id':'furniture','name':'Мебель','group':'Дом и ремонт','tag':'["shop"="furniture"]'},
    {'id':'hardware','name':'Инструменты и крепёж','group':'Дом и ремонт','tag':'["shop"="hardware"]'},
    {'id':'doityourself','name':'Строительный магазин','group':'Дом и ремонт','tag':'["shop"="doityourself"]'},
    {'id':'laundry','name':'Прачечная','group':'Услуги','tag':'["shop"="laundry"]'},
    {'id':'dry_cleaning','name':'Химчистка','group':'Услуги','tag':'["shop"="dry_cleaning"]'},
    {'id':'copyshop','name':'Копицентр','group':'Услуги','tag':'["shop"="copyshop"]'},
    {'id':'clothes','name':'Одежда','group':'Магазины','tag':'["shop"="clothes"]'},
    {'id':'shoes','name':'Обувь','group':'Магазины','tag':'["shop"="shoes"]'},
    {'id':'books','name':'Книги','group':'Магазины','tag':'["shop"="books"]'},
]
def category_info(value):
    if not isinstance(value,str):raise ValueError('Некорректная категория')
    for category in CATEGORIES:
        if category['id']==value:return category
    if value.startswith('custom:'):
        name=text(value[7:],'Категория',120,True)
        # A known business category must search OSM tags, not only a business
        # name containing the category word (e.g. a car wash named "Aqua").
        normalized=' '.join(name.casefold().replace('ё','е').split())
        aliases={'автомойки':'car_wash','мойка авто':'car_wash','car wash':'car_wash',
                 'кофейня':'cafe','кофейни':'cafe','кафе':'cafe','стоматология':'dentist',
                 'стоматологии':'dentist','салоны красоты':'beauty','салон красоты':'beauty',
                 'парикмахерские':'hair','парикмахерская':'hair'}
        for known in CATEGORIES:
            if normalized==known['name'].casefold().replace('ё','е') or aliases.get(normalized)==known['id']:
                return {'id':value,'name':name,'group':'Мои категории','tag':known['tag']}
        # Escape both regex metacharacters and Overpass string syntax.
        tag='["name"~'+json.dumps(re.escape(name),ensure_ascii=False)+',i]'
        return {'id':value,'name':name,'group':'Мои категории','tag':tag}
    raise ValueError('Выберите категорию из каталога или добавьте свою')


SCHEMA = '''
CREATE TABLE IF NOT EXISTS parser_runs (
 id TEXT PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id),
 parameters TEXT NOT NULL, status TEXT NOT NULL, progress TEXT NOT NULL,
 error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parser_candidates (
 run_id TEXT NOT NULL REFERENCES parser_runs(id), id TEXT NOT NULL, payload TEXT NOT NULL,
 company_id INTEGER REFERENCES companies(id), PRIMARY KEY(run_id,id));
CREATE TABLE IF NOT EXISTS parser_cache (
 key TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parser_imports (
 operation_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES parser_runs(id),
 ids TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parser_resumes (
 run_id TEXT PRIMARY KEY REFERENCES parser_runs(id), revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS parser_batches (
 run_id TEXT PRIMARY KEY REFERENCES parser_runs(id) ON DELETE CASCADE,
 parent_id TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS review_refresh_operations(id TEXT PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),job_id INTEGER,status TEXT NOT NULL,error TEXT NOT NULL,created_at TEXT NOT NULL);
'''
ACTIVE = ('queued','running','stopping')
MAX_BYTES = 2_000_000
CONNECT_TIMEOUT = 10
RESPONSE_TIMEOUT = 45
TOTAL_TIMEOUT = 55
RETRY_DELAY = 15
MAX_CITIES = 100
SERVERS = {
    'vk': {'name':'Overpass · VK Maps', 'host':'maps.mail.ru', 'method':'GET',
           'endpoint':'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
           'terms':'https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances'},
    'main': {'name':'Overpass · основной', 'host':'overpass-api.de',
             'endpoint':'https://overpass-api.de/api/interpreter',
             'terms':'https://dev.overpass-api.de/overpass-doc/en/preface/commons.html'},
    'coffee': {'name':'Overpass · Private.coffee', 'host':'overpass.private.coffee',
               'endpoint':'https://overpass.private.coffee/api/interpreter',
               'terms':'https://overpass.private.coffee/'},
}
logger=logging.getLogger(__name__)


def parameters(payload):
    if set(payload)-{'operation_id','source','server','connection','fallback','cities','categories','radius','per_pair','total_limit','confirm_external_request','enrich_contacts','browser_visible','all_pages','website_filter','crosscheck_osm','browser_radius'}:
        raise ValueError('Неподдерживаемые параметры поиска')
    operation_id(payload.get('operation_id'))
    source=payload.get('source')
    if source not in ('osm','demo','2gis','2gis-browser'):raise ValueError('Выберите OSM, 2ГИС или локальный DEMO')
    server=payload.get('server','main')
    if not isinstance(server,str) or server not in SERVERS:raise ValueError('Выберите сервер OSM из списка')
    connection=payload.get('connection','direct')
    if connection not in ('direct','system'):raise ValueError('Выберите прямое подключение или системный прокси')
    fallback=payload.get('fallback',False)
    visible=payload.get('browser_visible',False)
    if type(visible) is not bool or visible and source!='2gis-browser':raise ValueError('Видимое окно доступно только браузерному 2ГИС')
    enrich=payload.get('enrich_contacts',False)
    if type(enrich) is not bool:raise ValueError('Проверьте выбор автоматических контактов')
    if type(fallback) is not bool:raise ValueError('Проверьте выбор резервных серверов')
    if source in ('osm','2gis','2gis-browser') and payload.get('confirm_external_request') is not True:
        raise ValueError('Подтвердите внешний запрос выбранному источнику')
    cities=payload.get('cities');cats=payload.get('categories');radius=payload.get('radius')
    if not isinstance(cities,list) or not 1<=len(cities)<=MAX_CITIES:raise ValueError(f'Выберите от 1 до {MAX_CITIES} центров')
    if not isinstance(cats,list) or not 1<=len(cats)<=100 or any(not isinstance(c,str) for c in cats) or len(set(cats))!=len(cats):
        raise ValueError('Выберите разные категории из каталога')
    for category in cats:category_info(category)
    if type(radius) is not int or not 500<=radius<=20000:raise ValueError('Радиус должен быть от 500 до 20000 метров')
    per_pair=payload.get('per_pair',20);total_limit=payload.get('total_limit',1000)
    if type(per_pair) is not int or per_pair not in (20,50,100,200):raise ValueError('Объём пары: 20, 50, 100 или 200 объектов')
    if type(total_limit) is not int or not 1<=total_limit<=5000:raise ValueError('Общий объём должен быть от 1 до 5000 компаний')
    clean=[]
    for city in cities:
        if isinstance(city,str) and city in {c['id'] for c in CITIES}:
            clean.append(dict(next(c for c in CITIES if c['id']==city)))
        elif isinstance(city,dict) and set(city)=={'name','lat','lon'}:
            name=text(city['name'],'Город',120,True)
            lat,lon=city['lat'],city['lon']
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (lat,lon)) or not -85<=lat<=85 or not -180<=lon<=180:
                raise ValueError('Проверьте координаты центра города')
            clean.append({'id':'custom','name':name,'lat':round(lat,6),'lon':round(lon,6)})
        else:raise ValueError('Выберите известный город или задайте название и координаты')
    if len({(c['lat'],c['lon']) for c in clean})!=len(clean):raise ValueError('Центры городов повторяются')
    if 'all_pages' in payload and type(payload['all_pages']) is not bool:raise ValueError('Некорректный режим страниц')
    params={'source':source,'server':server,'connection':connection,'fallback':fallback,'cities':clean,'categories':cats,'radius':radius,'per_pair':per_pair,'total_limit':total_limit}
    website_filter = payload.get('website_filter', '')
    if website_filter not in ('', 'site-present', 'site-missing', 'site-builder', 'first-site'):
        raise ValueError('Выберите состояние сайта из списка')
    if website_filter:
        params['website_filter'] = website_filter
    for flag in ('crosscheck_osm','browser_radius'):
        if flag in payload:
            if type(payload[flag]) is not bool:raise ValueError('Проверьте параметры сверки и области поиска')
            params[flag]=payload[flag]
    if params.get('browser_radius') and source!='2gis-browser':raise ValueError('Местный радиус применяется только к браузерному 2ГИС')
    if payload.get('all_pages'):params['all_pages']=True
    if enrich:params['enrich_contacts']=True
    if visible:params['browser_visible']=True
    return params


def distance_m(a,b):
    lat_a,lat_b=math.radians(a['lat']),math.radians(b['lat'])
    delta_lon=math.radians(b['lon']-a['lon'])
    chord=math.sin((lat_b-lat_a)/2)**2+math.cos(lat_a)*math.cos(lat_b)*math.sin(delta_lon/2)**2
    return 12742017.6*math.asin(min(1,math.sqrt(chord)))


def bounds_for(city,radius):
    """A conservative spherical envelope, including wrapped antimeridian boxes."""
    angle=radius/6371008.8
    dy=math.degrees(angle)+.00001
    dx=math.degrees(math.asin(math.sin(angle)/math.cos(math.radians(city['lat']))))+.00001
    west=(city['lon']-dx+180)%360-180;east=(city['lon']+dx+180)%360-180
    return (city['lat']-dy,west,city['lat']+dy,east)


def query_for(city,category,radius,limit=20,*,bounded=True):
    if type(limit) is not int or not 1<=limit<=200:raise ValueError('Недопустимый объём запроса')
    tag=category_info(category)['tag']
    if not bounded:return f'[out:json][timeout:20][maxsize:67108864];nwr{tag}["name"](around:{radius},{city["lat"]},{city["lon"]});out body center {limit};'
    bbox=','.join(f'{v:.6f}' for v in bounds_for(city,radius))
    # Bound candidates before the more expensive exact radius filter. Keep nwr
    # and around: a bbox alone would silently change the advertised search shape.
    return f'[out:json][timeout:20][maxsize:67108864];nwr{tag}["name"]({bbox})->.nearby;nwr.nearby(around:{radius},{city["lat"]},{city["lon"]});out body center {limit};'


class ParserError(ValueError):
    def __init__(self,message,*,pair_only=False):
        super().__init__(message)
        self.pair_only=pair_only


def overpass(query,stop,server='main',connection_mode='direct'):
    """One allowlisted HTTPS request, interruptible after connection; no retries.

    Overpass can queue a request for 15s before the requested 20s execution.
    Response timeout must cover both. TLS and certificate verification stay on.
    OS DNS resolution is not made cancellable by Python's socket timeout.
    """
    if not isinstance(server,str) or server not in SERVERS:raise ParserError('Выберите сервер OSM из списка')
    if connection_mode not in ('direct','system'):raise ParserError('Выберите допустимый режим подключения OSM')
    if stop.is_set():return None
    connection=None;response=None
    deadline=time.monotonic()+TOTAL_TIMEOUT;phase='connect'
    try:
        if connection_mode=='system':
            try:host,port=system_proxy()
            except ValueError as exc:raise ParserError(str(exc)) from exc
            connection=http.client.HTTPSConnection(host,port,timeout=CONNECT_TIMEOUT)
            connection.set_tunnel(SERVERS[server]['host'],443)
        else:connection=http.client.HTTPSConnection(SERVERS[server]['host'],timeout=CONNECT_TIMEOUT)
        connection.connect()
        if stop.is_set():return None
        connection.sock=CancellableSocket(connection.sock,stop,deadline,RESPONSE_TIMEOUT)
        phase='response'
        encoded=urlencode({'data':query})
        method=SERVERS[server].get('method','POST')
        path=urlsplit(SERVERS[server]['endpoint']).path
        headers={'Accept':'application/json','User-Agent':f'LeadHunter-Desktop/{VERSION} (+https://github.com/vladburletov31-oss/project-efanova; bounded local pilot)'}
        if method=='GET':path+='?'+encoded
        else:headers['Content-Type']='application/x-www-form-urlencoded'
        connection.request(method,path,None if method=='GET' else encoded,headers)
        response=connection.getresponse()
        if stop.is_set():return None
        if response.status!=200:
            reason=('Сервер ограничил частоту запросов.' if response.status==429 else
                    'Шлюз сервиса не получил ответ вовремя.' if response.status==504 else
                    'Сервер не успел обработать запрос.' if response.status in (502,503,504) else
                    'Источник не принял запрос.')
            raise ParserError(f'OSM вернул HTTP {response.status}. {reason} Этот ответ не содержит данных пары; это не означает, что компаний нет. Состояние остальных попыток указано в журнале поиска.',pair_only=response.status in (502,503,504))
        length=response.getheader('Content-Length')
        if length is not None and (not length.isascii() or not length.isdigit()):
            raise ParserError('OSM вернул некорректный размер ответа. Поиск не завершён.')
        if length is not None and (len(length)>10 or int(length)>MAX_BYTES):raise ParserError('Ответ OSM превышает лимит 2 МБ')
        parts=[];size=0
        while not stop.is_set():
            if time.monotonic()>=deadline:raise RequestDeadline()
            chunk=response.read1(min(65536,MAX_BYTES+1-size))
            if not chunk:break
            size+=len(chunk)
            if size>MAX_BYTES:raise ParserError('Ответ OSM превышает лимит 2 МБ')
            parts.append(chunk)
        if stop.is_set():return None
        if time.monotonic()>=deadline:raise RequestDeadline()
        if length is not None and size!=int(length):raise ParserError('OSM вернул неполное тело ответа. Поиск не завершён; результаты этой пары не приняты.')
        try:return json.loads(b''.join(parts))
        except (ValueError,UnicodeError) as exc:raise ParserError('OSM вернул нечитаемый ответ') from exc
    except RequestCancelled:return None
    except RequestDeadline as exc:
        if stop.is_set():return None
        raise ParserError('Общее время ожидания OSM истекло. Данные этой пары не получены.',pair_only=phase=='response') from exc
    except TimeoutError as exc:
        if stop.is_set():return None
        reason=('Соединение с сервером OpenStreetMap не установлено вовремя.' if phase=='connect' else
                'Сервер OpenStreetMap не ответил вовремя после отправки запроса.')
        # A direct endpoint's connect timeout says nothing about another server.
        # A local proxy connect timeout remains a route failure (no direct bypass).
        raise ParserError(reason+' Этот ответ не содержит данных пары; это не означает, что компаний нет. Состояние остальных попыток указано в журнале поиска.',pair_only=connection_mode=='direct' or phase=='response') from exc
    except socket.gaierror as exc:
        if stop.is_set():return None
        raise ParserError('Не удалось определить адрес сервера OSM (DNS). Проверьте подключение. Поиск не завершён; автоповтора нет.') from exc
    except ssl.SSLError as exc:
        if stop.is_set():return None
        raise ParserError('Не удалось установить защищённое соединение с OpenStreetMap. Поиск не завершён. Проверка сертификата не отключалась; проверьте дату компьютера и соединение.') from exc
    except (ConnectionError,http.client.RemoteDisconnected) as exc:
        if stop.is_set():return None
        # A peer reset is transient like a response timeout. Reuse only the
        # existing bounded, opted-in fallback chain; the single request here
        # never retries. A failed explicit local proxy connection stays fatal.
        raise ParserError('Соединение с OpenStreetMap прервалось. Данные этой пары не получены; это не означает, что компаний нет. Разрешённые резервные попытки ограничены и отражаются в журнале.',pair_only=connection_mode=='direct' or phase=='response') from exc
    except (OSError,http.client.HTTPException) as exc:
        if stop.is_set():return None
        raise ParserError('Соединение с OpenStreetMap недоступно или прервалось. Поиск не завершён; это не означает, что компаний нет. Проверьте соединение или попробуйте позднее. Автоповтора нет.') from exc
    finally:
        if response:response.close()
        if connection:connection.close()


def osm_record_key(oid):
    return hashlib.sha256(('osm-object-v1|'+oid).encode()).hexdigest()


def gis_record_key(oid):
    return hashlib.sha256(('2gis-place-v1|'+oid).encode()).hexdigest()


def gis_contact_facts(item):
    """Use only explicit contacts returned by Places API with key permission."""
    from .contacts import DOMAINS, email_values, phone_values, social_link
    phones=[];emails=[];sites=[];links=[]
    groups=item.get('contact_groups')
    if not isinstance(groups,list):return {'phones':[], 'emails':[], 'sites':[], 'links':[]}
    for group in groups[:20]:
        if not isinstance(group,dict) or not isinstance(group.get('contacts'),list):continue
        for contact in group['contacts'][:40]:
            if not isinstance(contact,dict):continue
            kind=contact.get('type')
            if kind=='phone':
                phones.extend(phone_values(contact.get('value') or contact.get('text')))
            elif kind=='email':
                emails.extend(email_values(contact.get('value') or contact.get('text')))
            else:
                raw=contact.get('url') or contact.get('value') or contact.get('text')
                if not isinstance(raw,str):continue
                social=next((link for name in DOMAINS if (link:=social_link(name,raw))),None)
                if social:links.append(social)
                elif kind=='website':
                    try:sites.append(website_url(raw))
                    except ValueError:pass
    return {'phones':list(dict.fromkeys(phones))[:10], 'emails':list(dict.fromkeys(emails))[:8],
            'sites':list(dict.fromkeys(sites))[:8],
            'links':list({(link['kind'],link['url']):link for link in links}.values())[:40]}


def normalize_gis(items,city,category,fetched_at):
    label=category_info(category)['name']
    rows=[];seen=set()
    for item in items:
        if not isinstance(item,dict) or item.get('type')!='branch':continue
        oid=item.get('id');name=item.get('name')
        if not isinstance(oid,str) or not oid.isdigit() or not isinstance(name,str) or not name.strip() or oid in seen:continue
        seen.add(oid)
        point=item.get('point') or {}
        lon,lat=point.get('lon'),point.get('lat')
        coordinates={'lon':lon,'lat':lat} if all(type(v) in (float,int) and math.isfinite(v) for v in (lon,lat)) and -180<=lon<=180 and -90<=lat<=90 else None
        address=item.get('address_name') if isinstance(item.get('address_name'),str) else ''
        url='https://2gis.ru/firm/'+oid
        facts=gis_contact_facts(item)
        access='available' if isinstance(item.get('contact_groups'),list) else 'restricted'
        company=prepare_company({'name':name.strip()[:200],'city':city['name'],'category':label,'address':address[:300],
                                 'phone':'; '.join(facts['phones']),'website':facts['sites'][0] if facts['sites'] else '',
                                 'email':'; '.join(facts['emails']),
                                 'source_note':f'2ГИС Places API · {url} · получено {fetched_at}. '+
                                   ('Контактное поле API доступно; указанные контакты извлечены.' if access=='available' and any(facts.values()) else
                                    'Контактное поле API доступно, но в этой записи контактов нет.' if access=='available' else
                                    'Контактные данные не доступны этому API-ключу; это не означает, что их нет в 2ГИС.')})
        company['parser_data']={**company.get('parser_data',{}),'contacts':facts['links'],
                                'phones':facts['phones'],'email':'; '.join(facts['emails']),
                                'contact_access':access,
                                'website_observations':[{'url':site,'source_url':url,'observed_at':fetched_at,'status':'unconfirmed','confidence':'source_link','reason':'Ссылка в совпавшей карточке филиала 2ГИС; принадлежность сайта требует проверки'} for site in facts['sites']],
                                'website_check_status':'unconfirmed' if facts['sites'] else 'not_found_in_checked_sources' if access=='available' else 'unavailable'}
        if isinstance(item.get('latest_review_at'),str) and len(item['latest_review_at'])<64:company['parser_data']['latest_review_at']=item['latest_review_at']
        reviews=item.get('reviews') or {}
        rating=reviews.get('general_rating')
        count=reviews.get('general_review_count')
        if type(rating) in (int,float) and math.isfinite(rating) and 0<=rating<=5:
            company['parser_data'].update(rating=rating,rating_source='2ГИС',rating_url=url)
            if type(count) is int and count>=0:company['parser_data']['reviews_count']=count
            votes=reviews.get('general_rating_count')
            if type(votes) is int and votes>=0:company['parser_data']['ratings_count']=votes
        if item.get('is_closed') is True or item.get('is_deleted') is True:company['parser_data']['business_closed']=True
        company.update(classify(company))
        company['record_key']=gis_record_key(oid)
        company['fact_sources']={field:{'url':url,'method':'2ГИС Places API','fetched_at':fetched_at} for field in ('name','address') if company.get(field)}
        for field in ('phone','website'):
            if company.get(field):company['fact_sources'][field]={'url':url,'method':'Поле contact_groups 2ГИС Places API','fetched_at':fetched_at}
        for field in ('parser_data.email','parser_data.contacts'):
            if company['parser_data'].get(field.split('.')[1]):company['fact_sources'][field]={'url':url,'method':'Поле contact_groups 2ГИС Places API','fetched_at':fetched_at}
        rows.append({'id':'2gis/'+oid,'company':company,'coordinates':coordinates,'source_url':url,
                     'source_endpoint':'https://catalog.api.2gis.com/3.0/items','request_method':'GET',
                     'network_route':'direct','fetched_at':fetched_at,'category_id':category,'is_demo':False})
    return rows


def normalize(result,city,category,fetched_at,server='main',connection_mode='direct',limit=20):
    from .company_facts import tag_facts,country_context
    if isinstance(result,dict) and result.get('remark'):
        raise ParserError('OSM не завершил запрос полностью. Частичный ответ этой пары не принят.',pair_only=True)
    if not isinstance(result,dict) or not isinstance(result.get('elements'),list):
        raise ParserError('OSM не завершил запрос полностью. Частичный ответ этой пары не принят.')
    label=category_info(category)['name']
    rows=[];seen=set()
    for element in result['elements'][:limit]:
        if not isinstance(element,dict):continue
        kind=element.get('type');oid=element.get('id');tags=element.get('tags')
        if kind not in ('node','way','relation') or type(oid) is not int or oid<=0 or not isinstance(tags,dict):continue
        get=lambda k,limit: str(tags[k]).strip()[:limit] if isinstance(tags.get(k),str) else ''
        name=get('name',200)
        if not name:continue
        key=f'{kind}/{oid}'
        if key in seen:continue
        seen.add(key)
        facts=tag_facts(tags)
        coords=element if kind=='node' else element.get('center',{})
        lat,lon=(coords.get('lat'),coords.get('lon')) if isinstance(coords,dict) else (None,None)
        # Check coordinates independently of source tags. Missing centres are allowed.
        coordinates=({'lat':lat,'lon':lon} if all(type(v) in (int,float) and math.isfinite(v) for v in (lat,lon)) and -90<=lat<=90 and -180<=lon<=180 else None)
        source_url='https://www.openstreetmap.org/'+key
        row=prepare_company({'name':name,'city':city['name'],'category':label,'address':facts['address'],
                             'phone':facts['phone'],'website':facts['website'],
                             'source_note':f'OpenStreetMap contributors (ODbL) · {source_url} · получено {fetched_at}. Теги не подтверждают актуальность контактов или принадлежность сайта.'})
        for field in ('country','address','phone','website'):
            if facts.get(field):row[field]=facts[field]
        if not row['country']:row['country']=country_context(city['name'],coordinates)
        row['fact_sources']={field:{'url':source_url,'method':'Теги исходного объекта OSM','fetched_at':fetched_at} for field in ('country','address','phone','website') if facts.get(field)}
        if row['country'] and not facts.get('country'):row['fact_sources']['country']={'url':source_url,'method':'Контекст выбранного центра поиска, не тег организации','fetched_at':fetched_at}
        # Recompute the identity and presence after importing additional source tags.
        identity=prepare_company(row)
        row.update({k:identity[k] for k in ('record_key','presence','presence_label','presence_reason','next_action','next_reason')})
        row['record_key']=osm_record_key(key)
        row['parser_data']={**facts['parser_data'],'utc_offset':OFFSETS.get(city.get('id'))}
        row.update(classify(row))
        rows.append({'id':key,'company':row,'coordinates':coordinates,'source_url':source_url,
                     'source_endpoint':SERVERS[server]['endpoint'],
                     'request_method':SERVERS[server].get('method','POST'),
                     'network_route':connection_mode,
                     'fetched_at':fetched_at,'category_id':category,'is_demo':False})
    return rows


class ParserStore:
    def parser_state(self,run_id=None):
        if run_id is not None and (not isinstance(run_id,str) or not re.fullmatch('[a-f0-9]{32}',run_id)):raise ValueError('Неверный ID поиска')
        with self.connect() as db:
            history = [
                {'id': row['id'], 'status': row['status'], 'created_at': row['created_at'],
                 'parameters': json.loads(row['parameters']), 'candidate_count': row['candidate_count']}
                for row in db.execute('''
                    SELECT id, status, created_at, parameters,
                           (SELECT count(*) FROM parser_candidates WHERE run_id = parser_runs.id) AS candidate_count
                    FROM parser_runs
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT 30
                ''')
            ]
            run=db.execute('SELECT * FROM parser_runs WHERE id=?',(run_id,)).fetchone() if run_id else db.execute('SELECT * FROM parser_runs ORDER BY created_at DESC,rowid DESC LIMIT 1').fetchone()
            active=db.execute("SELECT id FROM parser_runs WHERE status IN ('queued','running','stopping') LIMIT 1").fetchone()
            if run_id and not run:raise LookupError('Поиск не найден')
            value=None
            if run:
                identities={r['record_key']:r['id'] for r in db.execute('SELECT id,record_key FROM companies')}
                # Old candidate links can point two branches at one company after
                # an old name-based merge. Trust the company's actual source ID.
                saved_osm={r['url']:r['id'] for r in db.execute("SELECT id,json_extract(payload,'$.parser_source.url') url FROM companies WHERE coalesce(json_extract(payload,'$.is_demo'),0)=0") if r['url']}
                candidates=[]
                for c in db.execute('SELECT * FROM parser_candidates WHERE run_id=? ORDER BY rowid',(run['id'],)):
                    item=json.loads(c['payload'])
                    from .contacts import contact_methods
                    item['company']['contact_methods']=contact_methods(item['company'])
                    item['prospect_assessment']=assess_prospect(item['company'])
                    linked=(c['company_id'] or identities.get(item['company']['record_key'])) if item['is_demo'] else saved_osm.get(item['source_url'])
                    candidates.append({**item,'company_id':linked})
                revision=db.execute('SELECT revision FROM parser_resumes WHERE run_id=?',(run['id'],)).fetchone()
                contact_states=[c.get('contact_crawl',{}).get('status','queued') for c in candidates if not c['is_demo']]
                contacts={'total':len(contact_states),'processed':sum(s in ('completed','failed') for s in contact_states),
                          'failed':contact_states.count('failed'),'running':contact_states.count('running')}
                value={**dict(run),'resume_revision':revision[0] if revision else 0,'parameters':json.loads(run['parameters']),'progress':json.loads(run['progress']),
                       'contacts':contacts,'candidates':candidates,'quality':summarize({**c['company'],'coordinates':c.get('coordinates'),'is_demo':c['is_demo']} for c in candidates)}
            history_ids=[r[0] for r in db.execute('SELECT id FROM parser_runs')]
            cached=db.execute('SELECT count(*) FROM parser_cache WHERE expires_at>?',(stamp(),)).fetchone()[0]
        return {'run':value,'history':history,'history_ids':history_ids,'active_id':active[0] if active else None,'cities':CITIES,'defaults':self.search_defaults(),
                'servers':[{'id':key,**{k:v for k,v in value.items() if k!='host'}} for key,value in SERVERS.items()],
                'system_proxy':proxy_status(),
                'categories':[{k:v for k,v in c.items() if k!='tag'} for c in CATEGORIES],
                'usage':{**self.source_usage('osm',2**31,2**31),'daily_limit':None,'monthly_limit':None,'day_remaining':None,'month_remaining':None,'warning':False},'cached_pairs':cached,
                'limits':{'cities':MAX_CITIES,'per_pair':[20,50,100,200],'total':5000,'interval_seconds':8}}

    def import_candidates(self,payload):
        if set(payload)!={'run_id','ids','operation_id'}:raise ValueError('Неверные поля добавления в базу')
        op=operation_id(payload['operation_id']);run_id=operation_id(payload['run_id']);ids=payload['ids']
        if not isinstance(ids,list) or not 1<=len(ids)<=5000 or any(not isinstance(v,str) or len(v)>80 for v in ids) or len(set(ids))!=len(ids):
            raise ValueError('Выберите 1–5000 разных найденных записей')
        encoded=json.dumps(sorted(ids));ts=stamp()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            replay=db.execute('SELECT * FROM parser_imports WHERE operation_id=?',(op,)).fetchone()
            if replay:
                if replay['run_id']!=run_id or replay['ids']!=encoded:raise SalesConflict('ID добавления уже использован для другого выбора')
                return {**json.loads(replay['result']),'replayed':True}
            rows=[db.execute('SELECT * FROM parser_candidates WHERE run_id=? AND id=?',(run_id,cid)).fetchone() for cid in ids]
            if any(r is None for r in rows):raise ValueError('Часть выбранных записей больше не доступна. Обновите результаты.')
            run=db.execute('SELECT status,parameters FROM parser_runs WHERE id=?',(run_id,)).fetchone()
            if run and run['status'] in ACTIVE and json.loads(run['parameters']).get('enrich_contacts'):
                raise SalesConflict('Дождитесь автоматической проверки контактов или остановите поиск перед добавлением в базу.')
            result={'new':0,'existing':0,'company_ids':[]}
            for row in rows:
                candidate=json.loads(row['payload']);company=candidate['company']
                if candidate['is_demo']:
                    old=db.execute('SELECT id FROM companies WHERE id=? OR record_key=? ORDER BY id LIMIT 1',(row['company_id'],company['record_key'])).fetchone()
                else:
                    company={**company,'record_key':gis_record_key(row['id'][5:]) if row['id'].startswith('2gis/') else osm_record_key(row['id'])}
                    old=db.execute("SELECT id FROM companies WHERE json_extract(payload,'$.parser_source.url')=? AND coalesce(json_extract(payload,'$.is_demo'),0)=0 ORDER BY id LIMIT 1",(candidate['source_url'],)).fetchone()
                    if old is None:old=db.execute('SELECT id FROM companies WHERE record_key=?',(company['record_key'],)).fetchone()
                if old:
                    cid=old[0];result['existing']+=1
                    if row['id'].startswith('2gis/') and not candidate['is_demo']:
                        from .contacts import merge_contact_data
                        saved=json.loads(db.execute('SELECT payload FROM companies WHERE id=?',(cid,)).fetchone()[0])
                        changed=False;added=[]
                        for field in ('phone','website'):
                            if not saved.get(field) and company.get(field):saved[field]=company[field];changed=True;added.append(field)
                        previous=saved.get('parser_data') or {}
                        incoming=company.get('parser_data') or {}
                        merged=merge_contact_data(previous,incoming)
                        for k in ('rating','reviews_count','ratings_count','rating_source','rating_url','business_closed','latest_review_at'):
                            if k in incoming:merged[k]=incoming[k]
                        if incoming.get('contact_access')=='available' and merged.get('contact_access')!='available':
                            merged['contact_access']='available'
                            saved['source_note']=company['source_note']
                        if merged!=previous:saved['parser_data']=merged;changed=True
                        if changed:
                            sources=saved.setdefault('fact_sources',{})
                            for field in added:
                                sources[field]=company['fact_sources'][field]
                            for field in ('email','contacts'):
                                if incoming.get(field) and not previous.get(field):
                                    sources.setdefault('parser_data.'+field,company['fact_sources']['parser_data.'+field])
                            saved.update(classify(saved))
                            db.execute('UPDATE companies SET payload=?,updated_at=? WHERE id=?',
                                       (json.dumps(saved,ensure_ascii=False,sort_keys=True),ts,cid))
                else:
                    company={**company,'coordinates':candidate['coordinates'],'parser_source':{
                        'url':candidate['source_url'],'endpoint':candidate.get('source_endpoint',''),
                        'network_route':candidate.get('network_route','direct'),
                        'request_method':candidate.get('request_method',''),
                        'query_shape':candidate.get('query_shape',''),
                        'fetched_at':candidate['fetched_at'],'license':'DEMO' if candidate['is_demo'] else '2GIS Places API' if row['id'].startswith('2gis/') else 'ODbL'}}
                    cid=db.execute('INSERT INTO companies(record_key,payload,created_at,updated_at) VALUES (?,?,?,?)',
                                   (company['record_key'],json.dumps(company,ensure_ascii=False,sort_keys=True),ts,ts)).lastrowid
                    result['new']+=1
                db.execute('UPDATE parser_candidates SET company_id=? WHERE run_id=? AND id=?',(cid,run_id,row['id']))
                result['company_ids'].append(cid)
            db.execute('INSERT INTO parser_imports VALUES (?,?,?,?,?)',(op,run_id,encoded,json.dumps(result),ts))
        return {**result,'replayed':False}


class ParserEngine:
    def __init__(self,store,transport=None):
        self.store=store;self.transport=transport
        self.lock=threading.RLock();self.stop=threading.Event();self.closed=False
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='workspace-parser')
        self.contact_fetcher_factory=None
        self.contact_progress={}
        self.work_gate=None
        self.browser_portal=None

    def crawl_contacts(self,rid,progress,job,site_only=False,params=None):
        from .candidate_contacts import CandidateCrawler,merge_facts
        crawler=CandidateCrawler(self.store,self.stop,self.contact_fetcher_factory)
        with self.store.connect() as db:
            rows=[json.loads(r[0]) for r in db.execute('SELECT payload FROM parser_candidates WHERE run_id=? ORDER BY rowid',(rid,))]
        self.contact_progress={'total':len(rows),'processed':sum(r.get('contact_crawl',{}).get('status') in ('completed','failed') for r in rows),'external_network_requested':self.contact_progress.get('external_network_requested',False)}
        for row in rows:
            if self.stop.is_set():break
            if row['is_demo'] or row.get('contact_crawl',{}).get('status') in ('completed','failed'):continue
            row['contact_crawl']={'status':'running'}
            self.save_contact_candidate(rid,row)
            details={'site_only':site_only}
            if params is not None:
                details['crosscheck_osm']=params.get('crosscheck_osm',True)
                details['first_site_only']=params.get('website_filter')=='first-site'
            company={**row['company'],'coordinates':row['coordinates'],
                     'parser_source':{'url':row['source_url'],'fetched_at':row['fetched_at']}}
            try:
                updates,issues=crawler.collect(company,details)
                if self.stop.is_set():raise InterruptedError()
                row['company']=merge_facts(company,updates,issues,crosscheck_status=details.get('crosscheck_status'))
                from .contacts import contact_methods
                methods=[m for m in contact_methods(row['company']) if m['kind']!='website']
                outcome='found' if methods else 'needs_website' if not row['company'].get('website') else 'unavailable' if issues else 'not_found'
                row['contact_crawl']={'status':'completed','outcome':outcome,'checked_at':stamp(),'issues':issues[:8]}
            except InterruptedError:
                row['contact_crawl']={'status':'cancelled'}
                self.save_contact_candidate(rid,row);break
            except Exception:
                row['contact_crawl']={'status':'failed','checked_at':stamp(),'issues':['Проверка контактов не завершена; исходные сведения сохранены']}
            self.save_contact_candidate(rid,row)
            self.contact_progress['processed']+=1
            self.contact_progress['external_network_requested']|=bool(details.get('external_network_requested'))
            self.update(rid,'running',progress,job=job)

    def save_contact_candidate(self,rid,row):
        with self.store.connect() as db:
            # UPDATE only: clearing a run must never resurrect it.
            db.execute('UPDATE parser_candidates SET payload=? WHERE run_id=? AND id=?',
                       (json.dumps(row,ensure_ascii=False),rid,row['id']))

    def check_site(self,rid,payload):
        """Create a single-candidate contact-only run; never requery Places or CRM."""
        operation_id(rid)
        if set(payload)!={'operation_id','candidate_id','website'}:raise ValueError('Укажите компанию и сайт для проверки')
        op=operation_id(payload['operation_id']);cid=payload['candidate_id']
        if not isinstance(cid,str) or not 1<=len(cid)<=80:raise ValueError('Неверный ID найденной компании')
        url=website_url(payload['website'])
        if not url:raise ValueError('Укажите HTTP/HTTPS адрес сайта')
        from .outbound import target_url
        target_url(url)
        with self.lock:
            if self.closed:raise ValueError('Рабочее пространство закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                old=db.execute('SELECT parameters FROM parser_runs WHERE id=?',(op,)).fetchone()
                marker={'run_id':rid,'candidate_id':cid,'website':url}
                if old:
                    if json.loads(old[0]).get('site_check')!=marker:raise SalesConflict('ID проверки уже использован с другими параметрами')
                    return {'run_id':op,'replayed':True}
                if db.execute('SELECT 1 FROM cleared_parser_runs WHERE id=?',(op,)).fetchone():raise SalesConflict('История проверки очищена; начните новую проверку')
                source=db.execute('SELECT parameters FROM parser_runs WHERE id=?',(rid,)).fetchone()
                candidate=db.execute('SELECT payload FROM parser_candidates WHERE run_id=? AND id=?',(rid,cid)).fetchone()
                if not source or not candidate:raise LookupError('Результат поиска не найден')
                row=json.loads(candidate[0])
                if row['is_demo']:raise ValueError('DEMO не проверяется во внешних источниках')
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone() or db.execute("SELECT 1 FROM review_refresh_operations WHERE status IN ('queued','running')").fetchone():raise SalesConflict('Сначала завершите или остановите текущий поиск')
                params={**json.loads(source[0]),'enrich_contacts':True,'site_check':marker}
                row['company']['website']=url
                row['company'].setdefault('fact_sources',{})['website']={'url':url,'method':'Сайт указан пользователем; принадлежность требует проверки','fetched_at':stamp()}
                row.pop('contact_crawl',None)
                ts=stamp();job=db.execute('INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)',
                    ('contact-check','Проверка контактов указанного сайта','queued','{}',ts,ts)).lastrowid
                db.execute('INSERT INTO parser_runs VALUES (?,?,?,?,?,?,?,?)',(op,job,json.dumps(params,ensure_ascii=False),'queued','[]','',ts,ts))
                db.execute('INSERT INTO parser_candidates(run_id,id,payload) VALUES (?,?,?)',(op,cid,json.dumps(row,ensure_ascii=False)))
            self.stop.clear();self.executor.submit(self.work_site,op,job)
        return {'run_id':op,'replayed':False}

    def work_site(self,rid,job):
        self.contact_progress={};final='completed'
        try:self.crawl_contacts(rid,[],job,site_only=True)
        except Exception:final='failed'
        finally:self.update(rid,'cancelled' if self.stop.is_set() else final,[],job=job)

    def start(self,payload):
        params=parameters(payload);rid=payload['operation_id'];encoded=json.dumps(params,ensure_ascii=False,sort_keys=True)
        with self.lock:
            if self.closed:raise ValueError('Рабочее пространство закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM cleared_parser_runs WHERE id=?',(rid,)).fetchone():raise SalesConflict('История этого запуска очищена. Создайте новый поиск.')
                old=db.execute('SELECT parameters FROM parser_runs WHERE id=?',(rid,)).fetchone()
                if old:
                    previous=json.loads(old[0]);previous.setdefault('server','main');previous.setdefault('connection','direct')
                    previous.setdefault('per_pair',20);previous.setdefault('total_limit',1000)
                    previous.setdefault('fallback',False)
                    if previous!=params:raise SalesConflict('ID запуска уже использован с другими параметрами')
                    return {'run_id':rid,'replayed':True}
                if params['source']=='osm' and params['connection']=='system':system_proxy()
                if params['source']=='2gis' and not self.store.gis_key():raise ValueError('Добавьте ключ 2ГИС в настройках перед поиском')
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone() or db.execute("SELECT 1 FROM review_refresh_operations WHERE status IN ('queued','running')").fetchone():raise SalesConflict('Один поиск уже выполняется. Остановите его или дождитесь результата.')
                ts=stamp();job=db.execute('INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)',
                    ('osm-search' if params['source']=='osm' else '2gis-search' if params['source']=='2gis' else '2gis-browser-search' if params['source']=='2gis-browser' else 'parser-demo','Поиск OSM' if params['source']=='osm' else 'Поиск 2ГИС' if params['source']=='2gis' else 'Поиск 2ГИС · браузер' if params['source']=='2gis-browser' else 'Поиск DEMO · вымышленные результаты','queued','{}',ts,ts)).lastrowid
                progress=[{'city':city['name'],'category':category_info(cat)['name'],'status':'queued','count':0,'cached':False} for city in params['cities'] for cat in params['categories']]
                db.execute('INSERT INTO parser_runs VALUES (?,?,?,?,?,?,?,?)',(rid,job,encoded,'queued',json.dumps(progress,ensure_ascii=False),'',ts,ts))
            self.stop.clear();self.executor.submit(self.work,rid,params,progress,job)
        return {'run_id':rid,'replayed':False}

    def next_batch(self,rid,payload):
        """Explicit bounded batch for unvisited pairs; retain the previous results."""
        operation_id(rid)
        if set(payload)!={'operation_id'}:raise ValueError('Укажите ID следующей партии')
        child=operation_id(payload.get('operation_id'))
        with self.lock:
            if self.closed:raise ValueError('Рабочее пространство закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM cleared_parser_runs WHERE id=?',(child,)).fetchone():raise SalesConflict('История этой партии очищена. Создайте новый поиск.')
                old=db.execute('SELECT parent_id FROM parser_batches WHERE run_id=?',(child,)).fetchone()
                if old:
                    if old[0]!=rid:raise SalesConflict('ID партии уже использован для другого поиска')
                    return {'run_id':child,'replayed':True}
                existing=db.execute('SELECT run_id FROM parser_batches WHERE parent_id=?',(rid,)).fetchone()
                if existing:return {'run_id':existing[0],'replayed':True}
                if db.execute('SELECT 1 FROM parser_runs WHERE id=?',(child,)).fetchone():raise SalesConflict('ID запуска уже использован')
                row=db.execute('SELECT * FROM parser_runs WHERE id=?',(rid,)).fetchone()
                if not row:raise LookupError('Поиск не найден')
                if row['status']!='limited':raise SalesConflict('Следующая партия доступна после набора выбранного объёма')
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone() or db.execute("SELECT 1 FROM review_refresh_operations WHERE status IN ('queued','running')").fetchone():raise SalesConflict('Сначала завершите другой активный поиск')
                params=json.loads(row['parameters']);progress=json.loads(row['progress'])
                only={i for i,p in enumerate(progress) if p['status'] not in ('completed','failed')}
                if not only:raise ValueError('Все направления уже обработаны')
                for i,p in enumerate(progress):
                    if i in only:
                        progress[i]={'city':p['city'],'category':p['category'],'status':'queued','count':0,'cached':False}
                    else:p['from_previous_batch']=True
                ts=stamp();job=db.execute('INSERT INTO jobs(kind,title,status,payload,created_at,updated_at) VALUES (?,?,?,?,?,?)',
                    ('osm-search' if params['source']=='osm' else '2gis-search' if params['source']=='2gis' else '2gis-browser-search' if params['source']=='2gis-browser' else 'parser-demo','Следующая партия поиска','queued','{}',ts,ts)).lastrowid
                db.execute('INSERT INTO parser_runs VALUES (?,?,?,?,?,?,?,?)',(child,job,row['parameters'],'queued',json.dumps(progress,ensure_ascii=False),'',ts,ts))
                db.execute('INSERT INTO parser_batches VALUES (?,?)',(child,rid))
            self.stop.clear();self.executor.submit(self.work,child,params,progress,job,only)
        return {'run_id':child,'replayed':False}

    def resume(self,rid,payload):
        operation_id(rid)
        if set(payload) not in ({'processed','revision'},{'processed','revision','mode'}) or payload.get('mode','remaining') not in ('remaining','failed') or any(type(payload[k]) is not int or not 0<=payload[k]<9007199254740991 for k in ('processed','revision')):
            raise ValueError('Укажите контрольное число обработанных пар')
        retry=payload.get('mode')=='failed';only=None
        with self.lock:
            if self.closed:raise ValueError('Рабочее пространство закрывается')
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT * FROM parser_runs WHERE id=?',(rid,)).fetchone()
                if not row:raise LookupError('Поиск не найден')
                progress=json.loads(row['progress'])
                processed=sum(p['status'] in ('completed','failed') for p in progress)
                revision=db.execute('SELECT revision FROM parser_resumes WHERE run_id=?',(rid,)).fetchone()
                if (revision[0] if revision else 0)!=payload['revision'] or processed!=payload['processed'] or row['status'] in ACTIVE:
                    return {'run_id':rid,'replayed':True}
                allowed=('paused','cancelled','interrupted','partial','failed') if retry else ('paused','cancelled','interrupted','partial','failed')
                if row['status'] not in allowed:
                    raise SalesConflict('Эту очередь нельзя продолжить. Обновите историю.')
                if db.execute("SELECT 1 FROM parser_runs WHERE status IN ('queued','running','stopping')").fetchone() or db.execute("SELECT 1 FROM review_refresh_operations WHERE status IN ('queued','running')").fetchone():
                    raise SalesConflict('Сначала завершите другой активный поиск')
                params=json.loads(row['parameters']);params.setdefault('per_pair',20);params.setdefault('total_limit',1000)
                if retry:
                    only={i for i,p in enumerate(progress) if p['status']=='failed'}
                    if not only:raise ValueError('Неудачных пар нет')
                    count=db.execute('SELECT count(*) FROM parser_candidates WHERE run_id=?',(rid,)).fetchone()[0]
                    if count>=params['total_limit']:raise ValueError('Достигнут выбранный объём результатов. Для большего объёма создайте новый поиск.')
                    for i in only:
                        p=progress[i];p.update(status='queued',cached=False,retries=p.get('retries',0)+1)
                        p.pop('error',None)
                else:
                    contacts_pending=params.get('enrich_contacts') and any(
                        not json.loads(r[0]).get('is_demo') and json.loads(r[0]).get('contact_crawl',{}).get('status') not in ('completed','failed')
                        for r in db.execute('SELECT payload FROM parser_candidates WHERE run_id=?',(rid,)))
                    if not contacts_pending and not any(p['status'] not in ('completed','failed') for p in progress):raise ValueError('Необработанных пар нет')
                    for p in progress:
                        if p['status'] not in ('completed','failed'):p.update(status='queued')
                db.execute('INSERT INTO parser_resumes VALUES (?,?) ON CONFLICT(run_id) DO UPDATE SET revision=excluded.revision',(rid,payload['revision']+1))
                db.execute("UPDATE parser_runs SET status='queued',progress=?,error='',updated_at=? WHERE id=?",(json.dumps(progress,ensure_ascii=False),stamp(),rid))
            self.stop.clear()
            if params.get('site_check'):self.executor.submit(self.work_site,rid,row['job_id'])
            else:self.executor.submit(self.work,rid,params,progress,row['job_id'],only)
        return {'run_id':rid,'replayed':False}

    def update(self,rid,status,progress,error='',rows=None,job=None):
        if status=='running':error=''
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for row in rows or []:
                db.execute('INSERT OR IGNORE INTO parser_candidates(run_id,id,payload) VALUES (?,?,?)',(rid,row['id'],json.dumps(row,ensure_ascii=False)))
            # Never lose a stop request racing with a completed network packet.
            if status=='running' and self.stop.is_set():status='stopping'
            db.execute('UPDATE parser_runs SET status=?,progress=?,error=?,updated_at=? WHERE id=?',(status,json.dumps(progress,ensure_ascii=False),error,stamp(),rid))
            if job:
                details={'source':'parser','events':[f'{p["city"]} · {p["category"]}: {p["status"]}, {p["count"]}' for p in progress if p['status']!='queued'][-200:],
                         'error':error,'network_requested':any(p.get('requested') for p in progress),'cost':0,'external_network_requested':any(p.get('requested') for p in progress)}
                if self.contact_progress:
                    details['contacts']=dict(self.contact_progress)
                    details['events'].append(f'Контакты: {self.contact_progress["processed"]} из {self.contact_progress["total"]}')
                    details['external_network_requested']|=self.contact_progress['external_network_requested']
                job_status={'partial':'failed','paused':'interrupted','limited':'completed'}.get(status,status)
                db.execute('UPDATE jobs SET status=?,payload=?,updated_at=? WHERE id=?',(job_status,json.dumps(details,ensure_ascii=False),stamp(),job))

    def reserve(self):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');ts=stamp()
            last=db.execute("SELECT created_at FROM source_attempts WHERE source='osm' ORDER BY id DESC LIMIT 1").fetchone()
            if last:
                wait=8-(datetime.now(timezone.utc)-datetime.fromisoformat(last[0])).total_seconds()
                if wait>0:return wait
            db.execute('INSERT INTO source_attempts(source,created_at) VALUES (?,?)',('osm',ts))
        return 0

    def fetch_rows(self,query,params,pair,rid,progress,job,city,cat,preferred=None):
        first=preferred if params.get('fallback') and preferred in SERVERS else params['server']
        servers=[first]
        if params.get('fallback'):servers += [first]+[s for s in SERVERS if s!=first]
        for number,server in enumerate(servers):
            alternate=number==1 and server==first
            if alternate:
                pair['status']='waiting';self.update(rid,'running',progress,'Временный отказ. Через 15 секунд проверим один резервный вариант того же радиуса; число попыток ограничено.',job=job)
                if self.stop.wait(RETRY_DELAY):return None
            while not self.stop.is_set():
                wait=self.reserve()
                if not wait:break
                pair['status']='waiting';self.update(rid,'running',progress,job=job);self.stop.wait(wait)
            if self.stop.is_set():return None
            pair.update(status='running',requested=True,server=server)
            attempt={'server':server,'status':'running','query_shape':'circle' if alternate else 'bounded','started_at':stamp()}
            pair['attempts']=pair.get('attempts',[])[-19:]+[attempt]
            self.update(rid,'running',progress,job=job)
            try:
                actual_query=query_for(city,cat,params['radius'],200 if params.get('all_pages') else params['per_pair'],bounded=False) if alternate else query
                result=(self.transport(actual_query,self.stop) if self.transport else overpass(actual_query,self.stop,server,params['connection']))
                if self.stop.is_set():return None
                rows=normalize(result,city,cat,stamp(),server,params['connection'],200 if params.get('all_pages') else params['per_pair'])
                for row in rows:row['query_shape']=attempt['query_shape']
                attempt['status']='completed'
                return rows
            except ParserError as exc:
                attempt.update(status='failed',error=str(exc))
                if not exc.pair_only or number==len(servers)-1:raise
                self.update(rid,'running',progress,'Временный отказ источника. Следующий резервный сервер будет запрошен последовательно, с общей задержкой.',job=job)

    def work(self,rid,params,progress,job,only=None):
        if self.work_gate is None:return self._work(rid,params,progress,job,only)
        with self.work_gate.slot(self.stop):
            return self._work(rid,params,progress,job,only)

    def _work(self,rid,params,progress,job,only=None):
        self.contact_progress={}
        error='';final='completed';index=0;consecutive_errors=0
        params.setdefault('per_pair',20);params.setdefault('total_limit',1000)
        tasks=[(city,cat) for city in params['cities'] for cat in params['categories']]
        preferred=next((p.get('server') for p in reversed(progress) if p['status']=='completed' and p.get('server') in SERVERS),None)
        try:
            with self.store.connect() as db:
                found={r[0] for r in db.execute('SELECT id FROM parser_candidates WHERE run_id=?',(rid,))}
            for index,(city,cat) in enumerate(tasks):
                pair=progress[index]
                if only is not None and index not in only:continue
                if pair['status'] in ('completed','failed'):continue
                if self.stop.is_set():break
                if len(found)>=params['total_limit']:final='limited';error='Достигнут выбранный лимит результатов. Для расширения поиска увеличьте лимит; полнота выдачи источника не гарантируется.';break
                pair['status']='running';self.update(rid,'running',progress,job=job)
                ts=stamp();query=query_for(city,cat,params['radius'],200 if params.get('all_pages') else params['per_pair'])
                key=hashlib.sha256(('v5|'+params['source']+'|'+params['server']+'|'+params['connection']+'|'+query+'|'+city['name']).encode()).hexdigest()
                if params.get('fallback'):key+='-fallback'
                if params['source']=='demo':
                    rows=[]
                    for n in range(3):
                        company=prepare_company({'name':f'Учебная {pair["category"]} {n+1}',
                            'city':city['name'],'category':pair['category'],'address':f'Вымышленная улица, {n+1}',
                            'phone':'+79990000000','website':'https://example.invalid/demo' if n==1 else '',
                            'source_note':'Вымышленная запись DEMO. Внешние источники не запрашивались.'},demo=True)
                        rows.append({'id':f'demo-{index}-{n}','company':company,'coordinates':None,'source_url':'',
                                     'fetched_at':ts,'category_id':cat,'is_demo':True})
                    if self.stop.wait(.12):break
                elif params['source']=='2gis-browser':
                    from .gis_browser import fetch as browser_fetch,as_places,BrowserSearchError
                    label=category_info(cat)['name']
                    excluded=set()
                    browser_limit=min(params['per_pair'],params['total_limit']-len(found))
                    def browser_rows(items):
                        normalized=normalize_gis(as_places(items),city,cat,stamp())
                        for row in normalized:
                            row['source_endpoint']='https://2gis.ru/'
                            row['network_route']='browser'
                            company=row['company']
                            company['source_note']='Браузерный 2ГИС · публичная карточка организации.'
                            for evidence in company.get('fact_sources',{}).values():
                                evidence['method']='Публичная карточка 2ГИС, браузер; принадлежность требует проверки'
                        if not params.get('browser_radius'):return normalized
                        kept=[]
                        for row in normalized:
                            point=row['coordinates']
                            if point and distance_m(city,point)<=params['radius']:kept.append(row)
                            else:excluded.add(row['id'])
                        return kept
                    def persist_item(item):
                        incoming=browser_rows([item])
                        incoming=[r for r in incoming if r['id'] not in found]
                        incoming=incoming[:max(0,params['total_limit']-len(found))]
                        found.update(r['id'] for r in incoming)
                        pair['count']=pair.get('count',0)+len(incoming)
                        self.update(rid,'running',progress,rows=incoming,job=job)
                    def manual_wait(waiting):
                        pair['manual_verification']=waiting
                        self.update(rid,'running',progress,job=job)
                    try:
                        pair['requested']=True
                        options={'visible':True,'on_wait':manual_wait} if params.get('browser_visible') else {}
                        if self.browser_portal:options.update(portal=self.browser_portal,visible=True,on_wait=manual_wait)
                        items=browser_fetch(city,label,browser_limit,self.stop,persist_item,known_ids=found,**options)
                        rows=browser_rows(items)
                        if excluded:pair['radius_excluded']=len(excluded)
                        if self.stop.is_set():break
                    except BrowserSearchError as exc:
                        pair.update(status='failed',error=str(exc));error=str(exc)
                        from app.collectors.base import CollectorBlocked
                        consecutive_errors+=1
                        if isinstance(exc.__cause__,CollectorBlocked) or consecutive_errors>=3:
                            final='paused';break
                        self.update(rid,'running',progress,'Одна пара недоступна. Продолжаем остальные; неудачную можно повторить отдельно.',job=job)
                        continue
                elif params['source']=='2gis':
                    try:
                        label=category_info(cat)['name']
                        def page_received(items,page_number):
                            incoming=[r for r in normalize_gis(items,city,cat,stamp()) if r['id'] not in found]
                            retained=[]
                            for row in incoming:
                                if len(found)>=params['total_limit']:break
                                found.add(row['id']);retained.append(row)
                            pair.update(pages=page_number,count=pair.get('count',0)+len(retained),requested=True)
                            self.update(rid,'running',progress,rows=retained,job=job)
                        options={'on_page':page_received} if params.get('all_pages') else {}
                        items=gis_fetch(self.store.gis_key(),city,label,params['radius'],min(200,params['total_limit']-len(found)) if params.get('all_pages') else params['per_pair'],self.stop,**options)
                        if self.stop.is_set():break
                        rows=normalize_gis(items,city,cat,stamp())
                        pair['requested']=True
                    except PlacesError as exc:
                        partial=normalize_gis(getattr(exc,'partial_items',[]),city,cat,stamp())
                        retained=[]
                        for item in partial:
                            if item['id'] not in found and len(found)<params['total_limit']:
                                found.add(item['id']);retained.append(item)
                        if retained:
                            pair.update(count=len(partial),retained=len(retained),requested=True)
                            self.update(rid,'running',progress,rows=retained,job=job)
                        pair.update(status='failed',error=str(exc))
                        error=str(exc)
                        consecutive_errors+=1
                        if getattr(exc,'temporary',False) and consecutive_errors<3:
                            self.update(rid,'running',progress,'Временная ошибка одной пары 2ГИС. Продолжаем остальные направления.',job=job)
                            continue
                        final='paused' if exc.limit or getattr(exc,'temporary',False) else 'failed'
                        break
                else:
                    with self.store.connect() as db:
                        cached=db.execute('SELECT payload FROM parser_cache WHERE key=? AND expires_at>?',(key,ts)).fetchone()
                    if cached:rows=json.loads(cached[0]);pair['cached']=True
                    else:
                        try:
                            rows=self.fetch_rows(query,params,pair,rid,progress,job,city,cat,preferred)
                            if self.stop.is_set():break
                            preferred=pair.get('server')
                        except ParserError as exc:
                            if not exc.pair_only:raise
                            pair.update(status='failed',error=str(exc));consecutive_errors+=1
                            logger.warning('Parser pair failed: run=%s exception_type=%s',rid,type(exc.__cause__ or exc).__name__)
                            if consecutive_errors>=3 and index<len(tasks)-1:
                                final='paused';error='Источник отказал в трёх запросах подряд. Очередь сохранена. Продолжите оставшееся позднее или повторите поиск с другим сервером.';break
                            self.update(rid,'running',progress,'Обработка отдельной пары завершилась ошибкой; продолжаем оставшиеся выбранные пары. Доступные попытки перечислены в журнале.',job=job)
                            continue
                        with self.store.connect() as db:
                            expiry=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(timespec='seconds')
                            db.execute('INSERT INTO parser_cache VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,fetched_at=excluded.fetched_at,expires_at=excluded.expires_at',
                                       (key,json.dumps(rows,ensure_ascii=False),stamp(),expiry))
                            db.execute('DELETE FROM parser_cache WHERE expires_at<=?',(stamp(),))
                consecutive_errors=0
                accepted=[]
                for row in rows:
                    if row['id'] in found:continue
                    if len(found)>=params['total_limit']:break
                    found.add(row['id']);accepted.append(row)
                pair.update(status='completed',count=len(rows),retained=len(accepted),limited=len(items)>=browser_limit if params['source']=='2gis-browser' else len(rows)>=(200 if params.get('all_pages') else params['per_pair']))
                pair.pop('error',None)
                self.update(rid,'running',progress,rows=accepted,job=job)
                if params.get('enrich_contacts') and 'crosscheck_osm' in params and params['source']!='demo' and index<len(tasks)-1 and not self.stop.is_set():
                    self.crawl_contacts(rid,progress,job,params=params)
                if len(found)>=params['total_limit']:final='limited';error='Достигнут выбранный лимит результатов. Для расширения поиска увеличьте лимит; полнота выдачи источника не гарантируется.';break
            if final=='completed' and any(p['status']=='failed' for p in progress):
                final='failed';error='Не получены данные для '+str(sum(p['status']=='failed' for p in progress))+' из '+str(len(progress))+' пар. '+next((p.get('error','') for p in progress if p['status']=='failed'),'')+' Остальные ошибки указаны у каждой пары.'
            if final=='completed' and only is not None and any(p['status'] not in ('completed','failed') for p in progress):
                final='paused';error='Неудачные пары обработаны. Оставшаяся очередь сохранена; её можно продолжить отдельно.'
            if params.get('enrich_contacts') and params['source']!='demo' and not self.stop.is_set():
                self.crawl_contacts(rid,progress,job,params=params)
        except ParserError as exc:
            error=str(exc);final='failed'
            logger.warning('Parser failed: run=%s exception_type=%s',rid,type(exc.__cause__ or exc).__name__)
        except Exception as exc:
            logger.error('Parser handler failed: run=%s exception_type=%s',rid,type(exc).__name__)
            error='Внутренняя ошибка обработчика поиска. Подробности типа ошибки записаны в локальный журнал; доступность источника по этому отказу не установлена. Автоповтора нет.';final='failed'
        finally:
            if self.stop.is_set():final='cancelled'
            elif final=='failed' and any(p['status']=='completed' for p in progress):final='partial'
            for number,pair in enumerate(progress):
                if only is not None and number not in only:continue
                if pair['status'] not in ('completed','failed'):
                    pair['status']=('queued' if final in ('paused','partial','failed') and number!=index else 'cancelled' if final=='cancelled' else
                                    'failed' if number==index and final in ('failed','partial') else 'skipped')
                    if number==index and pair['status']=='failed':pair['error']=error
            if final=='partial':
                done=sum(p['status']=='completed' for p in progress);failed=sum(p['status']=='failed' for p in progress)
                error=f'Получены данные для {done} из {len(progress)} пар. Требуют повтора: {failed}. Причины указаны рядом с каждой парой; успешные результаты сохранены.'
            self.update(rid,final,progress,error,job=job)

    def cancel(self,rid):
        operation_id(rid)
        with self.lock:
            with self.store.connect() as db:
                # Hold the writer reservation before waking the worker. Otherwise
                # its final 'cancelled' commit can be overwritten by 'stopping'.
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT status FROM parser_runs WHERE id=?',(rid,)).fetchone()
                if not row:raise LookupError('Поиск не найден')
                if row[0] not in ACTIVE:return {'status':row[0]}
                self.stop.set()
                db.execute("UPDATE parser_runs SET status='stopping',updated_at=? WHERE id=?",(stamp(),rid))
        return {'status':'stopping'}

    def close(self):
        with self.lock:self.closed=True;self.stop.set()
        self.executor.shutdown(wait=True)
