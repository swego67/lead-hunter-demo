"""Bounded, cached weather lookup at a fixed public endpoint."""
import http.client
import json
import math
import threading
import time
from urllib.parse import urlencode

_cache = {}
_lock = threading.Lock()

def current_weather(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (ValueError, TypeError):
        raise ValueError('Некорректные координаты погоды')
    if not math.isfinite(lat) or not math.isfinite(lon) or not -85 <= lat <= 85 or not -180 <= lon <= 180:
        raise ValueError('Некорректные координаты погоды')
    key = (round(lat, 4), round(lon, 4))
    with _lock:
        cached = _cache.get(key)
        if cached and time.monotonic() - cached[0] < 900:
            return cached[1]
    connection = http.client.HTTPSConnection('api.open-meteo.com', timeout=8)
    try:
        connection.request('GET', '/v1/forecast?' + urlencode(dict(latitude=key[0], longitude=key[1], current='temperature_2m,weather_code', timezone='UTC')))
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError('Погодный сервис временно недоступен')
        raw = response.read(64001)
        if len(raw) > 64000:
            raise ValueError('Некорректный ответ погоды')
        data = json.loads(raw)['current']
        temperature, code = data['temperature_2m'], data['weather_code']
        if type(temperature) not in (int, float) or not math.isfinite(temperature) or not -100 <= temperature <= 70:
            raise ValueError('Некорректная температура')
        description = 'Ясно' if code == 0 else 'Переменная облачность' if code in (1, 2) else 'Пасмурно' if code == 3 else 'Туман' if code in (45, 48) else 'Снег' if code in (71, 73, 75, 77, 85, 86) else 'Гроза' if code in (95, 96, 99) else 'Дождь' if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82) else 'Нет описания'
        result = dict(ok=True, temperature=temperature, description=description, time=data['time']+'Z', source='Open-Meteo')
    except (OSError, http.client.HTTPException, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Погода недоступна. Повторите позже.') from exc
    finally:
        connection.close()
    with _lock:
        if len(_cache) >= 100:
            _cache.clear()
        _cache[key] = (time.monotonic(), result)
    return result
