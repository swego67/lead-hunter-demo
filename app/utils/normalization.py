import base64
import binascii
import re
from urllib.parse import parse_qsl, unquote, urlsplit, urlunsplit


# Ссылки на карточки, каталоги, соцсети и сервисы бронирования не являются
# сайтом-визиткой организации. Если 2ГИС отдаёт такую ссылку, сайт считаем
# отсутствующим и не показываем её пользователю.
NON_BUSINESS_WEBSITE_DOMAINS = frozenset({
    "yclients.com", "dikidi.net", "dikidi.ru", "sonline.su", "yandex.com",
    "bing.com", "duckduckgo.com", "microsoft.com",
    "2gis.ru", "2gis.com", "otello.ru", "yandex.ru", "ya.ru",
    "google.com", "google.ru", "maps.google.com", "booking.com",
    "zoon.ru", "flamp.ru", "yell.ru", "spravker.ru", "orgpage.ru",
    "blizko.ru", "pulscen.ru", "tiu.ru", "avito.ru", "farpost.ru",
    "wildberries.ru", "ozon.ru", "vk.com", "vkontakte.ru", "instagram.com",
    "facebook.com", "ok.ru", "max.ru", "vk.ru", "t.me", "telegram.me", "youtube.com",
    "youtu.be", "rutube.ru", "tiktok.com", "x.com", "twitter.com",
    "pinterest.com", "dzen.ru", "m.me", "linktr.ee", "taplink.cc", "taplink.ru",
    "mssg.me", "wa.me", "whatsapp.com", "onelink.me", "2gis.am",
    "prodoctorov.ru", "doctu.ru", "napopravku.ru", "docdoc.ru", "sberhealth.ru",
    "tripadvisor.ru", "tripadvisor.com", "foursquare.com", "2do2go.ru", "mestam.info",
    "cataloxy.ru", "list-org.com", "rusprofile.ru", "checko.ru", "sbis.ru",
})


def _valid_public_host(host: str) -> bool:
    """Accept domain names and reject UI text accidentally parsed as a URL."""
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    if len(ascii_host) > 253 or "." not in ascii_host:
        return False
    labels = ascii_host.rstrip(".").split(".")
    return (
        len(labels[-1]) >= 2
        and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.I)
                for label in labels)
    )


def _is_non_business_host(host: str) -> bool:
    if any(host == domain or host.endswith(f".{domain}")
           for domain in NON_BUSINESS_WEBSITE_DOMAINS):
        return True
    # 2GIS has country domains (2gis.am, 2gis.kz and others), which must never
    # be mistaken for the website of the organization shown in a card.
    return re.fullmatch(r"(?:[a-z0-9-]+\.)*2gis\.[a-z]{2,}(?:\.[a-z]{2,})?", host) is not None


def normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    result = re.sub(r"\s+", " ", value).strip().lower()
    return result or None


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if digits.startswith("8") and len(digits) == 11:
        digits = "7" + digits[1:]
    return digits or None


def normalize_url(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip()
    try:
        parsed = urlsplit(raw if "://" in raw else f"https://{raw}")
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.username or parsed.password:
        return None
    host = (parsed.hostname or "").lower().removeprefix("www.").rstrip(".")
    if not _valid_public_host(host):
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    netloc = host if port is None else f"{host}:{port}"
    path = parsed.path.rstrip("/")
    return urlunsplit(("https", netloc, path, parsed.query, ""))


def normalize_business_website(value: str | None) -> str | None:
    """Return a normalized business website, excluding directory/social links."""
    normalized = normalize_url(value)
    if not normalized:
        return None
    host = (urlsplit(normalized).hostname or "").lower().removeprefix("www.")
    if not host:
        return None
    if _is_non_business_host(host):
        return None
    return normalized


def extract_business_website_from_contact(href: str | None,
                                          label: str | None) -> str | None:
    """Extract a verified organization website from a visible contact link.

    2GIS wraps contact URLs in ``link.2gis.ru`` using either a base64 payload
    marked as a ``website`` contact or a legacy 1.2 query-string target.
    For both wrapped and direct links, the visible label
    must itself be the same domain.  This prevents footer, booking and social
    links from becoming an organization's website.
    """
    if not href or not label:
        return None
    label_url = normalize_business_website(label.strip())
    generic_label = label.strip().casefold() in {"сайт", "официальный сайт", "website"}
    if not label_url and not generic_label:
        return None

    parsed = urlsplit(href.strip())
    wrapper_host = (parsed.hostname or "").lower().removeprefix("www.")
    target = href
    typed_website = False
    if wrapper_host == "link.2gis.ru":
        if parsed.path.startswith("/1.2/"):
            # Legacy links put the URL in the query KEY, with an empty value.
            # Require one unambiguous target; domain matching below still
            # rejects advertising, booking, and unrelated footer links.
            targets = [key for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                       if not value and key.startswith(("https://", "http://"))]
            if len(targets) != 1:
                return None
            target = targets[0]
        else:
            encoded = unquote(parsed.path.rstrip("/").split("/")[-1])
            try:
                padding = "=" * (-len(encoded) % 4)
                decoded = base64.urlsafe_b64decode(encoded + padding).decode("utf-8")
            except (binascii.Error, UnicodeDecodeError, ValueError):
                return None
            if not re.search(r'"type"\s*:\s*"website"', decoded):
                return None
            typed_website = True
            target = next((line.strip() for line in decoded.splitlines()
                           if line.strip()), "")

    website = normalize_business_website(target)
    if not website:
        return None
    if not label_url:
        return website if typed_website and generic_label else None
    website_host = (urlsplit(website).hostname or "").lower().removeprefix("www.")
    label_host = (urlsplit(label_url).hostname or "").lower().removeprefix("www.")
    # Browsers expose IDN hrefs as punycode while their labels remain Cyrillic.
    return website if website_host.encode("idna") == label_host.encode("idna") else None


def domain_from_url(value: str | None) -> str | None:
    normalized = normalize_url(value)
    return urlsplit(normalized).netloc if normalized else None


def record_key(source: str, source_id: str | None, source_url: str | None,
               name: str | None, phone: str | None, address: str | None) -> str:
    if source_id:
        return f"{source}:id:{source_id}"
    if source_url:
        return f"{source}:url:{normalize_url(source_url)}"
    parts = [normalize_text(name) or "", normalize_phone(phone) or "", normalize_text(address) or ""]
    return f"{source}:fallback:{'|'.join(parts)}"
