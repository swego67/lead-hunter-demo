"""Explicit evidence states: a URL is a candidate, never proof of ownership."""
import hashlib
from urllib.parse import urlsplit, urlunsplit


PRESENCE = {
    "OWN_SITE_VERIFIED": "Сайт подтверждён",
    "SITE_CANDIDATE": "Сайт требует проверки",
    "SOCIAL_ONLY_OBSERVED": "Обнаружена соцсеть",
    "SERVICE_PAGE_OBSERVED": "Страница сервиса",
    "NOT_FOUND_IN_CHECKED_SOURCES": "Сайт не найден при проверке",
    "UNKNOWN": "Недостаточно данных",
}
CONTACT_STATUSES = ("Не связывались", "На рассмотрении", "Напомнить позже", "Заинтересован", "Отказ", "Завершено")
SOCIAL = ("instagram.com", "facebook.com", "vk.com", "vk.ru", "t.me", "telegram.me", "ok.ru", "max.ru", "wa.me")
SERVICES = ("taplink.cc", "taplink.ru", "linktr.ee", "yclients.com", "dikidi.net", "2gis.ru", "2gis.kz", "maps.google.com")


def text(value, field, maximum=500, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(f"Поле «{field}» должно быть текстом")
    value = value.strip()
    if len(value) > maximum or (required and not value):
        raise ValueError(f"Проверьте поле «{field}» (до {maximum} символов)")
    return value


def website_url(value):
    value = text(value, "Сайт", 1500)
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError()
        parsed.port
        if any(c.isspace() for c in parsed.netloc) or "\\" in value:
            raise ValueError()
    except ValueError as exc:
        raise ValueError("Сайт должен быть HTTP(S)-адресом без логина и пароля") from exc
    # Do not persist query strings/fragments: imports may accidentally contain tokens.
    return urlunsplit((parsed.scheme, parsed.netloc.lower(), parsed.path or "", "", ""))


def stamp_site_evidence(company,crosscheck_status):
    data=company.setdefault('parser_data',{})
    if crosscheck_status:
        data['site_crosscheck']={'source':'OpenStreetMap','status':crosscheck_status}
    if classify(company)['presence'] in ('OWN_SITE_VERIFIED','SITE_CANDIDATE'):
        if data.get('website_check_status')=='not_found_in_checked_sources':
            data['website_check_status']='unconfirmed'
    elif crosscheck_status=='matched':
        data['website_check_status']='not_found_in_checked_sources'


def classify(company):
    url = company.get("website", "")
    hostname = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    matches = lambda domains: any(hostname == d or hostname.endswith("." + d) for d in domains)
    contacts=(company.get('parser_data') or {}).get('contacts',[])
    linked_social=not url and any(isinstance(c,dict) and c.get('kind') in ('vk','instagram','facebook','ok') and c.get('url') for c in contacts)
    if matches(SOCIAL) or linked_social:
        code, reason = "SOCIAL_ONLY_OBSERVED", "В записи обнаружена соцсеть. Наличие отдельного сайта ещё не установлено."
    elif matches(SERVICES):
        code, reason = "SERVICE_PAGE_OBSERVED", "Обнаружена страница стороннего сервиса. Это не оценка её качества."
    elif url:
        # Ownership can only be asserted by a recorded, explicit verification.
        if company.get("ownership_evidence"):
            code, reason = "OWN_SITE_VERIFIED", company["ownership_evidence"]
        else:
            code, reason = "SITE_CANDIDATE", "URL указан в записи; принадлежность компании не проверена."
    elif company.get("checked_sources") or (company.get("parser_data") or {}).get("website_check_status")=="not_found_in_checked_sources":
        code, reason = "NOT_FOUND_IN_CHECKED_SOURCES", "В указанных проверенных источниках сайт не обнаружен. Это не доказывает его отсутствия."
    else:
        code, reason = "UNKNOWN", "Недостаточно проверенных сведений, чтобы сделать вывод о сайте."
    opportunity = {
        "OWN_SITE_VERIFIED": ("Исследовать сайт", "Сначала оцените фактическое состояние сайта."),
        "SITE_CANDIDATE": ("Проверить ссылку", "Подтвердите связь сайта с компанией."),
        "SOCIAL_ONLY_OBSERVED": ("Изучить присутствие", "Уточните наличие сайта и потребность компании."),
        "SERVICE_PAGE_OBSERVED": ("Изучить присутствие", "Уточните задачи, которые решает текущая страница."),
        "NOT_FOUND_IN_CHECKED_SOURCES": ("Подготовить предложение", "В проверенных источниках сайт не найден. Уточните у компании, есть ли действующий сайт."),
        "UNKNOWN": ("Дополнить данные", "Добавьте сведения до подготовки предложения."),
    }[code]
    return {"presence": code, "presence_label": PRESENCE[code], "presence_reason": reason,
            "next_action": opportunity[0], "next_reason": opportunity[1]}


def prepare_company(record, demo=False):
    from .contacts import source_contacts, email_values, phone_values
    if not isinstance(record, dict):
        raise ValueError("Каждая компания должна быть объектом")
    company = {key: text(record.get(key), label, limit, required) for key, label, limit, required in (
        ("name", "Название", 200, True), ("city", "Город", 120, True),
        ("country", "Страна", 120, False), ("category", "Категория", 160, False),
        ("address", "Адрес", 500, False), ("phone", "Телефон", 100, False),
        ("source_note", "Происхождение", 1000, False),
    )}
    company["website"] = website_url(record.get("website", ""))
    company["source"] = "demo" if demo else "manual_import"
    company["is_demo"] = bool(demo)
    company["checked_sources"] = text(record.get("checked_sources"), "Проверенные источники", 1000)
    # Verification is not accepted from an arbitrary import field.
    company["ownership_evidence"] = record.get("ownership_evidence", "") if demo else ""
    contacts=source_contacts(record)
    email=text(record.get('email'), 'Почта',1000)
    if contacts or email or record.get('opening_hours'):
        company['parser_data']={'contacts':contacts,'email':'; '.join(email_values(email)),
            'phones':phone_values(company['phone']),'opening_hours':text(record.get('opening_hours'),'Расписание',300)}
    identity = "|".join(company[k].casefold() for k in ("name", "country", "city", "phone", "website"))
    company["record_key"] = hashlib.sha256((company["source"] + "|" + identity).encode()).hexdigest()
    company.update(classify(company))
    return company


def csv_cell(value):
    value = "" if value is None else str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


def draft_message(company, service="Разработка сайтов"):
    """A transparent local template, deliberately not marketed as AI generation."""
    name = company["name"]
    openings = {
        "OWN_SITE_VERIFIED": "Изучаю, как компании представляют свои услуги в интернете.",
        "SITE_CANDIDATE": "Нашёл ссылку на сайт, связанную с вашей компанией; хотел бы уточнить, актуальна ли она.",
        "SOCIAL_ONLY_OBSERVED": "В вашей карточке есть ссылка на социальную сеть. Хотел бы уточнить, есть ли у вас отдельный сайт.",
        "SERVICE_PAGE_OBSERVED": "В вашей карточке указана страница сервиса. Хотел бы узнать, закрывает ли она все ваши задачи.",
        "NOT_FOUND_IN_CHECKED_SOURCES": "В проверенных мной источниках не удалось найти ваш сайт. Подскажите, есть ли актуальная ссылка?",
        "UNKNOWN": "Хотел бы уточнить, где можно посмотреть актуальную информацию о ваших услугах.",
    }
    return f"Здравствуйте! Обращаюсь к команде «{name}». {openings[company['presence']]} Моя специализация — {service.lower()}. Если вопрос актуален, могу показать вариант представления ваших услуг."
