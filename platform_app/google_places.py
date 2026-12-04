"""Places (New) adapter. Server access must opt in to the HTTP transport.

Do not persist provider responses. A live transport needs explicit code-level
authorization; an environment key or a browser payload cannot enable it.
"""
import json
import socket
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .domain import text

ENDPOINT = "https://places.googleapis.com/v1/places:searchText"
FIELDS = "places.id,places.displayName,places.formattedAddress,places.websiteUri,places.internationalPhoneNumber,places.googleMapsUri,places.attributions"
MAX_RESPONSE = 1_000_000
SCENARIOS = {"success": "Успешный ответ", "empty": "Ничего не найдено", "denied": "Доступ запрещён",
             "quota": "Квота Google исчерпана", "timeout": "Тайм-аут", "unavailable": "Сервис недоступен",
             "malformed": "Некорректный ответ"}
ERRORS = {
    "not_enabled": "Реальный Google отключён: сначала нужно настроить доступ и условия использования.",
    "missing_key": "Не настроен серверный ключ Google Places.",
    "terms_required": "Перед подключением ознакомьтесь с условиями Google Places и подтвердите допустимость своего сценария при запуске сервера.",
    "denied": "Google отклонил доступ. Проверьте API, ограничения ключа и платёжный профиль.",
    "quota": "Квота Google исчерпана. Автоматический повтор не выполняется.",
    "timeout": "Google не ответил вовремя. Результат неизвестен; автоматического повтора нет.",
    "unavailable": "Сервис Google временно недоступен. Автоматического повтора нет.",
    "invalid_request": "Google отклонил параметры запроса.",
    "malformed": "Ответ Google не соответствует ожидаемому формату.",
    "network": "Не удалось связаться с Google. Проверьте подключение.",
}


class PlacesError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(ERRORS[code])


@dataclass(frozen=True)
class Search:
    country: str
    city: str
    query: str
    limit: int

    @classmethod
    def parse(cls, payload):
        limit = payload.get("limit", 3)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError("Лимит Google должен быть целым числом от 1 до 20")
        values = [text(payload.get(key), label, 160, True) for key, label in
                  (("country", "Страна"), ("city", "Город"), ("query", "Категория или название"))]
        return cls(*values, limit)

    def body(self):
        # Location words guide text search; they are not proof of geographic completeness.
        return {"textQuery": f"{self.query}, {self.city}, {self.country}", "languageCode": "ru", "pageSize": self.limit}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HttpTransport:
    def __init__(self, key="", *, authorized=False):
        self._key = key
        self._authorized = authorized

    def __call__(self, body):
        if not self._authorized:
            raise PlacesError("not_enabled")
        if not isinstance(self._key, str) or not self._key.strip() or any(c in self._key for c in "\r\n"):
            raise PlacesError("missing_key")
        req = Request(ENDPOINT, data=json.dumps(body).encode("utf-8"), method="POST", headers={
            "Content-Type": "application/json", "X-Goog-Api-Key": self._key, "X-Goog-FieldMask": FIELDS})
        try:
            with build_opener(NoRedirect()).open(req, timeout=15) as response:
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    raise PlacesError("malformed")
                return response.status, raw
        except HTTPError as exc:
            # Never return/log the provider error body, URL, headers, or key.
            exc.close()
            return exc.code, b""
        except (TimeoutError, socket.timeout):
            raise PlacesError("timeout") from None
        except URLError as exc:
            raise PlacesError("timeout" if isinstance(exc.reason, TimeoutError) else "network") from None
        except OSError:
            raise PlacesError("network") from None


def safe_url(value):
    if not isinstance(value, str) or len(value) > 4000 or any(c.isspace() for c in value) or "\\" in value:
        return ""
    try:
        parts = urlsplit(value)
        if parts.scheme in ("https", "http") and parts.hostname and not parts.username and not parts.password:
            return value
    except ValueError:
        pass
    return ""


def field(value, max_length=1000):
    if not isinstance(value, str) or len(value) > max_length:
        raise PlacesError("malformed")
    return value


def search_places(search, transport=None):
    """One request, no retries, pagination, logging, cache, or DB writes."""
    status, raw = (transport if transport is not None else HttpTransport())(search.body())
    if status != 200:
        code = {400: "invalid_request", 401: "denied", 403: "denied", 429: "quota", 408: "timeout", 504: "timeout"}.get(status)
        raise PlacesError(code or ("unavailable" if 500 <= status <= 599 else "network"))
    try:
        if not isinstance(raw, bytes) or len(raw) > MAX_RESPONSE:
            raise PlacesError("malformed")
        data = json.loads(raw)
        if not isinstance(data, dict) or "error" in data:
            raise PlacesError("malformed")
        rows = data.get("places", [])
        if not isinstance(rows, list) or len(rows) > 20:
            raise PlacesError("malformed")
        results = []
        for row in rows[:search.limit]:
            if not isinstance(row, dict):
                raise PlacesError("malformed")
            display = row.get("displayName", {})
            if not isinstance(display, dict):
                raise PlacesError("malformed")
            place_id = field(row.get("id"), 300)
            if not place_id:
                raise PlacesError("malformed")
            attributions = row.get("attributions", [])
            if not isinstance(attributions, list) or len(attributions) > 50:
                raise PlacesError("malformed")
            providers = []
            for item in attributions:
                if not isinstance(item, dict):
                    raise PlacesError("malformed")
                providers.append({"name": field(item.get("provider", "")), "url": safe_url(item.get("providerUri", ""))})
            website = safe_url(row.get("websiteUri", ""))
            results.append({"place_id": place_id, "name": field(display.get("text", "Без названия")),
                            "address": field(row.get("formattedAddress", "")), "website": website,
                            "phone": field(row.get("internationalPhoneNumber", ""), 100),
                            "maps_url": safe_url(row.get("googleMapsUri", "")), "attributions": providers,
                            "website_state": "Сайт указан источником; принадлежность не проверена" if website else
                                             "Сайт не указан в ответе; это не доказывает его отсутствие"})
        return results
    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        if isinstance(exc, PlacesError):
            raise
        raise PlacesError("malformed") from None


def synthetic_transport(scenario):
    """Deliberately fictional response shaped like Places. Never accesses a socket."""
    if scenario not in SCENARIOS:
        raise ValueError("Выберите допустимый тестовый сценарий")

    def respond(body):
        if scenario == "timeout":
            raise PlacesError("timeout")
        if scenario in ("denied", "quota", "unavailable"):
            return {"denied": 403, "quota": 429, "unavailable": 503}[scenario], b""
        if scenario == "malformed":
            return 200, b'{"places":null}'
        rows = [] if scenario == "empty" else [
            {"id": "synthetic-place-1", "displayName": {"text": "DEMO · Мятная мастерская"},
             "formattedAddress": "Вымышленный адрес · тест адаптера", "websiteUri": "https://mint-workshop.example",
             "attributions": [{"provider": "Синтетический набор Lead Hunter"}]},
            {"id": "synthetic-place-2", "displayName": {"text": "DEMO · Студия горизонта"},
             "formattedAddress": "Вымышленный адрес · тест адаптера"},
            {"id": "synthetic-place-3", "displayName": {"text": "DEMO · Пространство"},
             "websiteUri": "https://instagram.com/example"},
        ]
        return 200, json.dumps({"places": rows[:body["pageSize"]]}, ensure_ascii=False).encode("utf-8")
    return respond
