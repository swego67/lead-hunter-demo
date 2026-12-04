"""Small, rate-limited search fallback through public search result pages."""
import base64
import threading
import re
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote, urlsplit
from playwright.sync_api import sync_playwright
from app.utils.normalization import normalize_business_website
from app.leads.website_verifier import TRANSLITERATION, LEGAL_WORDS

_SEARCH_LOCK = threading.Lock()
_UNAVAILABLE_UNTIL = {}


@dataclass
class SearchResult:
    urls: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    completed: bool = False


def search_target(href):
    if not href:
        return None
    try:
        parsed = urlsplit(href)
        query = parse_qs(parsed.query)
        if parsed.hostname in {"duckduckgo.com", "html.duckduckgo.com"} and "uddg" in query:
            href = query["uddg"][0]
        if parsed.hostname in {"www.bing.com", "bing.com"} and parsed.path == "/ck/a":
            encoded = query.get("u", [""])[0]
            if not encoded.startswith("a1"):
                return None
            encoded = encoded[2:]
            href = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        elif parsed.path == "/url" and (not parsed.hostname or parsed.hostname in {"www.google.com", "google.com"}):
            href = query.get("q", query.get("url", [""]))[0]
        return normalize_business_website(href)
    except (ValueError, UnicodeError):
        return None


def relevant_result(organization, text, url):
    def tokens(value):
        return set(re.findall(r"[a-zа-я0-9]{3,}", value.casefold()))
    brand = tokens(organization.name or "") - LEGAL_WORDS
    haystack = (text + " " + url).casefold()
    matches = sum(token in haystack or token.translate(TRANSLITERATION) in haystack for token in brand)
    phone = re.sub(r"\D", "", organization.phone or "")
    return (bool(brand) and matches >= min(2, len(brand))) or bool(
        len(phone) >= 10 and phone[-10:] in re.sub(r"\D", "", text))


def find_website_candidates(organization, settings):
    result = SearchResult()
    name = (organization.name or "").strip()
    if not name:
        result.notes.append("Поиск невозможен: нет названия организации")
        return result
    city = organization.detected_city or organization.city or ""
    queries = [f'"{name}" {city} официальный сайт']
    if organization.phone:
        queries.append(f'"{name}" "{organization.phone}"')
    limit = max(1, min(6, int(settings.website.get("search_max_candidates", 4))))
    engines = [
        ("DuckDuckGo", "https://html.duckduckgo.com/html/?q=", "a.result__a"),
        ("Bing", "https://www.bing.com/search?q=", "#b_results li.b_algo h2 a"),
        ("Яндекс", "https://yandex.ru/search/?text=", "li.serp-item a:has(h2), li.serp-item a.OrganicTitle-Link"),
        ("Google", "https://www.google.com/search?q=", "#search a:has(h3)"),
    ]
    # Only one search browser per app process; site analysis has its own queue.
    with _SEARCH_LOCK, sync_playwright() as playwright:
        browser_options = {"headless": bool(settings.headless)}
        if settings.browser_executable_path:
            browser_options["executable_path"] = settings.browser_executable_path
        browser = playwright.chromium.launch(**browser_options)
        page = browser.new_page()
        try:
            seen = set()
            for query in queries:
                for engine, endpoint, selector in engines:
                    if _UNAVAILABLE_UNTIL.get(engine, 0) > time.monotonic():
                        note = f"{engine}: временно пропущен после недоступности поиска"
                        if note not in result.notes:
                            result.notes.append(note)
                        continue
                    try:
                        response = page.goto(endpoint + quote(query), wait_until="domcontentloaded",
                                             timeout=int(settings.website.get("timeout_ms", 15000)))
                        page.wait_for_timeout(1200)
                        body = page.locator("body").inner_text(timeout=2000).casefold()
                        blocked = response is not None and response.status >= 400
                        blocked |= any(x in body for x in ("unusual traffic", "подтвердите, что вы не робот", "verify you are human", "select all squares containing", "bots use duckduckgo too"))
                        if blocked or "/sorry" in page.url or "showcaptcha" in page.url or "consent.google" in page.url:
                            _UNAVAILABLE_UNTIL[engine] = time.monotonic() + 900
                            result.notes.append(f"{engine}: поиск недоступен, проверка не обходилась")
                            continue
                        links = page.locator(selector).evaluate_all("""els => els.map(el => ({
                          href: el.href, text: (el.closest('li.b_algo, li.serp-item, .result') || el.parentElement.parentElement).innerText
                        }))""")
                        if not links:
                            result.notes.append(f"{engine}: выдача не распознана или пуста")
                            continue
                        result.completed = True
                        accepted = 0
                        for link in links:
                            candidate = search_target(link["href"])
                            if not candidate:
                                continue
                            if not relevant_result(organization, link["text"], candidate):
                                continue
                            host = urlsplit(candidate).hostname
                            if host in seen:
                                continue
                            seen.add(host)
                            result.urls.append(candidate)
                            accepted += 1
                            if len(result.urls) >= limit:
                                return result
                        if accepted:
                            break
                        result.notes.append(f"{engine}: подходящих результатов по названию и контактам не найдено")
                    except Exception as exc:
                        _UNAVAILABLE_UNTIL[engine] = time.monotonic() + 120
                        result.notes.append(f"{engine}: {type(exc).__name__}")
                if len(result.urls) >= limit:
                    break
        finally:
            browser.close()
    return result
