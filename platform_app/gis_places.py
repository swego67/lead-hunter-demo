"""Bounded 2GIS Places lookup; the API key never enters logs or saved runs."""
import http.client
import json
import math
import threading
import socket
from urllib.parse import urlencode

HOST = 'catalog.api.2gis.com'
PATH = '/3.0/items'
FIELDS = 'items.point,items.address,items.rubrics,items.schedule,items.contact_groups,items.reviews'


class PlacesError(Exception):
    def __init__(self, message, *, limit=False, temporary=False, partial_items=None):
        super().__init__(message)
        self.limit = limit
        self.temporary = temporary
        self.partial_items = list(partial_items or [])


def fetch(key, city, category, radius, count, stop, *, on_page=None):
    if not key:
        raise PlacesError('Ключ 2ГИС не задан. Добавьте его в настройках.')
    if stop.is_set():
        return None
    collected=[];seen=set()
    pages=min(20, math.ceil(count/10))
    for page in range(1, pages+1):
        if stop.is_set():return None
        requested=min(10,count-len(collected))
        query=urlencode({'q':category,'location':f"{city['lon']},{city['lat']}",'radius':radius,'type':'branch',
                         'page_size':requested,'page':page,'fields':FIELDS,'key':key})
        connection=http.client.HTTPSConnection(HOST, timeout=20)
        finished=threading.Event()
        def cancel_connection(connection=connection,finished=finished):
            while not finished.wait(.1):
                if stop.is_set():
                    try:
                        if getattr(connection,'sock',None):connection.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:pass
                    connection.close();return
        watcher=threading.Thread(target=cancel_connection,daemon=True,name='2gis-cancel');watcher.start()
        try:
            connection.request('GET', PATH+'?'+query, headers={'Accept':'application/json','User-Agent':'LeadHunter-Desktop/0.42'})
            response=connection.getresponse()
            if response.status in (401,403):raise PlacesError('Ключ 2ГИС недействителен, истёк или не имеет доступа к Places API.')
            if response.status==429:raise PlacesError('Достигнут лимит запросов 2ГИС. Поиск остановлен; проверьте лимит ключа в кабинете.',limit=True)
            if response.status!=200:raise PlacesError(f'2ГИС вернул HTTP {response.status}. Повторите поиск позднее.',temporary=response.status>=500 or response.status==408)
            body=response.read(2_000_001)
            if len(body)>2_000_000:raise PlacesError('Ответ 2ГИС превысил допустимый размер.')
            data=json.loads(body)
            code=data.get('meta',{}).get('code')
            if code==429:raise PlacesError('Достигнут лимит запросов 2ГИС. Проверьте остаток в кабинете.',limit=True)
            if code in (401,403):raise PlacesError('Ключ 2ГИС недействителен, истёк или не имеет доступа к Places API.')
            if code!=200:
                detail=str(data.get('meta',{}).get('error') or data.get('error') or '')[:180].replace(key,'[hidden]')
                raise PlacesError(f'2ГИС вернул код {code!r}: {detail}. Проверьте параметры и лимит ключа в кабинете.')
            items=data.get('result',{}).get('items')
            if not isinstance(items,list):raise PlacesError('2ГИС вернул некорректный список организаций.')
            new=[]
            for item in items:
                oid=item.get('id') if isinstance(item,dict) else None
                if not isinstance(oid,str) or oid in seen:continue
                seen.add(oid);new.append(item)
            collected.extend(new)
            if on_page:on_page(new,page)
            if not new and items:break
            if len(items)<requested or len(collected)>=count:break
        except PlacesError as exc:
            exc.partial_items=list(collected)
            raise
        except (OSError,TimeoutError,http.client.HTTPException,ValueError) as exc:

            if stop.is_set():return None
            raise PlacesError('Не удалось получить полный ответ 2ГИС. Проверьте сеть или повторите позднее.',temporary=True,partial_items=collected) from exc
        finally:
            finished.set();connection.close()
    return collected[:count]
