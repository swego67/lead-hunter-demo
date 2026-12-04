import re
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import urlsplit

from app.utils.normalization import normalize_business_website, normalize_phone


class WebsiteStatus(StrEnum):
    NO_WEBSITE = "NO_WEBSITE"
    WEBSITE_FOUND = "WEBSITE_FOUND"
    WEBSITE_VERIFIED = "WEBSITE_VERIFIED"
    WEBSITE_UNCERTAIN = "WEBSITE_UNCERTAIN"
    WEBSITE_BLOCKED = "WEBSITE_BLOCKED"


@dataclass
class WebsiteEvidence:
    final_url: str | None = None
    title: str | None = None
    og_title: str | None = None
    text: str | None = None
    schema_text: str | None = None
    emails: list[str] = field(default_factory=list)


@dataclass
class WebsiteVerification:
    status: WebsiteStatus
    confidence: float
    reasons: list[str] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        return self.status == WebsiteStatus.WEBSITE_VERIFIED


LEGAL_WORDS = {
    "ооо", "оао", "пао", "зао", "ип", "компания", "группа", "центр", "сеть",
    "group", "llc", "ltd", "inc", "официальный", "сайт",
}
TRANSLITERATION = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "j", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
})


def _tokens(value: str | None) -> set[str]:
    tokens = set(re.findall(r"[a-zа-я0-9]+", (value or "").casefold().replace("ё", "е")))
    return {token for token in tokens if len(token) >= 3 and token not in LEGAL_WORDS}


def _name_domain_match(name: str | None, host: str) -> bool:
    domain = host.removeprefix("www.").split(".")[0]
    compact_domain = re.sub(r"[^a-zа-я0-9]", "", domain.casefold())
    for token in _tokens(name):
        variants = {token, token.translate(TRANSLITERATION)}
        if any(len(variant) >= 3 and variant in compact_domain for variant in variants):
            return True
    return False


def _name_in_text(name: str | None, text: str | None) -> bool:
    name_tokens = _tokens(name)
    text_tokens = _tokens(text)
    return bool(name_tokens and (name_tokens & text_tokens))


def _evidence(value) -> WebsiteEvidence:
    if value is None:
        return WebsiteEvidence()
    if isinstance(value, WebsiteEvidence):
        return value
    if isinstance(value, dict):
        accepted = WebsiteEvidence.__dataclass_fields__
        return WebsiteEvidence(**{key: item for key, item in value.items() if key in accepted})
    return WebsiteEvidence(**{
        key: getattr(value, key)
        for key in WebsiteEvidence.__dataclass_fields__
        if hasattr(value, key)
    })


def verify_business_website(organization, website, evidence=None, require_contacts=False) -> WebsiteVerification:
    normalized = normalize_business_website(website)
    if not normalized:
        return WebsiteVerification(WebsiteStatus.NO_WEBSITE, 0.0, ["Собственный домен не найден"])

    details = _evidence(evidence)
    if details.final_url and not normalize_business_website(details.final_url):
        return WebsiteVerification(WebsiteStatus.WEBSITE_UNCERTAIN, 0.0,
                                   ["Ссылка перенаправляет на каталог, соцсеть или сервис записи"])
    host = (urlsplit(details.final_url or normalized).hostname or "").casefold().removeprefix("www.")
    confidence = 0.25
    reasons = ["Ссылка ведёт на допустимый самостоятельный домен"]
    names = [
        value for value in (
            getattr(organization, "name", None),
            getattr(organization, "brand", None),
        ) if value
    ]

    if any(_name_domain_match(name, host) for name in names):
        confidence += 0.50
        reasons.append("Название организации совпадает с доменом")
    title_text = " ".join(filter(None, (details.title, details.og_title)))
    if any(_name_in_text(name, title_text) for name in names):
        confidence += 0.20
        reasons.append("Название найдено в title или og:title")
    if any(_name_in_text(name, details.schema_text) for name in names):
        confidence += 0.15
        reasons.append("Название подтверждено schema.org")
    if any(_name_in_text(name, details.text) for name in names):
        confidence += 0.10
        reasons.append("Название найдено на странице")

    expected_phone = normalize_phone(getattr(organization, "phone", None))
    page_digits = re.sub(r"\D", "", details.text or "")
    phone_match = bool(expected_phone and len(expected_phone) >= 10 and expected_phone[-10:] in page_digits)
    if phone_match:
        confidence += 0.25
        reasons.append("Телефон совпадает с карточкой организации")

    address_tokens = _tokens(getattr(organization, "address", None))
    page_tokens = _tokens(details.text)
    if address_tokens and len(address_tokens & page_tokens) >= min(2, len(address_tokens)):
        confidence += 0.15
        reasons.append("Адрес совпадает с карточкой организации")

    expected_email = str(getattr(organization, "email", None) or "").casefold()
    page_emails = {email.casefold() for email in details.emails}
    if expected_email and expected_email in page_emails:
        confidence += 0.20
        reasons.append("Email совпадает с карточкой организации")
    elif any(email.endswith(f"@{host}") for email in page_emails):
        confidence += 0.15
        reasons.append("Контактный email использует домен сайта")

    confidence = round(min(confidence, 1.0), 2)
    # Search-engine results may belong to a namesake business. A domain/name
    # match alone must never turn them into this organization's official site.
    if require_contacts and not phone_match:
        return WebsiteVerification(WebsiteStatus.WEBSITE_UNCERTAIN, min(confidence, 0.65),
                                   reasons + ["Сайт из поиска: телефон из карточки не подтверждён"])
    status = (
        WebsiteStatus.WEBSITE_VERIFIED
        if confidence >= 0.70
        else WebsiteStatus.WEBSITE_UNCERTAIN
    )
    if status == WebsiteStatus.WEBSITE_UNCERTAIN:
        reasons.append("Недостаточно признаков принадлежности сайта бизнесу")
    return WebsiteVerification(status, confidence, reasons)
