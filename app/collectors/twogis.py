import logging
import time
from urllib.parse import quote, urljoin, urlsplit
from playwright.sync_api import (
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)
from app.collectors.base import (
    BaseCollector, CollectorBlocked, CollectorNoResults, CollectorTransientError,
    CollectorUnrecognizedResults,
)
from app.db.models import Organization
from app.leads.location_validator import configured_aliases, detect_city_from_address
from app.utils.debug import NullTrace
from app.utils.normalization import extract_business_website_from_contact

logger = logging.getLogger(__name__)


CITY_SLUGS = {
    "краснодар": "krasnodar",
    "новороссийск": "novorossiysk",
    "армавир": "armavir",
    "сочи": "sochi",
    "анапа": "anapa",
    "геленджик": "gelendzhik",
    "туапсе": "tuapse",
    "ейск": "eysk",
}


class TwoGisCollector(BaseCollector):
    source = "2gis"

    def __init__(self, settings):
        self.settings = settings
        self.selectors = {
            "card": "a[href*='/firm/']",
            "name": "[class*='title'], [class*='name']",
            # Current 2GIS cards expose these fields through stable link
            # semantics. Generated CSS class names change frequently.
            "address": "a[href*='/geo/']",
            "phone": "a[href^='tel:'], [class*='phone']",
            "website": "a[href^='http']",
            "category": "a[href*='/rubricId/']",
            **(settings.selectors or {}),
        }
        self.stats = {
            "cards_seen": 0,
            "unique_cards": 0,
            "yielded": 0,
            "resume_skipped": 0,
            "parse_failed": 0,
            "detail_failed": 0,
            "duplicate_count": 0,
            "network_requested": False,
            "http_status": None,
            "final_url": None,
            "captcha_detected": False,
            "unrecognized_cards": 0,
        }

    def collect(self, city: str, query: str, limit: int, trace=None, known_keys=None):
        trace = trace or NullTrace()
        known_keys = known_keys or set()
        slug = (self.settings.city_slugs.get(city)
                or self.settings.city_slugs.get(city.lower())
                or CITY_SLUGS.get(city.lower())
                or city.lower().replace(" ", "-"))
        url = f"https://2gis.ru/{quote(slug)}/search/{quote(query)}"
        self._search_url = url
        self._search_page = 1
        trace.event("browser.start", city=city, city_slug=slug, query=query, remaining_limit=limit,
                    resume_keys=len(known_keys))
        with sync_playwright() as playwright:
            collector_headless = self.settings.collector_headless
            browser_options = {"headless": bool(self.settings.headless if collector_headless is None
                                               else collector_headless)}
            if self.settings.browser_executable_path:
                browser_options["executable_path"] = self.settings.browser_executable_path
            browser = playwright.chromium.launch(**browser_options)
            page = browser.new_page()
            detail_page = browser.new_page()
            try:
                logger.info("[2GIS] Search: %s / %s", query, city)
                trace.event("search.goto", url=url)
                self.stats["network_requested"] = True
                response = self._goto_with_retry(page, url)
                trace.event("search.response", status=response.status if response else None, final_url=page.url)
                self._check_http_response(response, page, trace)
                self._check_block(page)
                trace.event("search.block_check")
                processed = set()
                yielded = 0
                total_cards_seen = 0
                while yielded < limit:
                    cards = page.locator(self.selectors["card"])
                    count = cards.count()
                    total_cards_seen = max(total_cards_seen, count)
                    self.stats["cards_seen"] = total_cards_seen
                    trace.event("search.cards", count=count, unique=len(processed))
                    for index in range(count):
                        if yielded >= limit:
                            break
                        card = cards.nth(index)
                        try:
                            item = self._parse_card(card, city, query)
                        except Exception:
                            self.stats["parse_failed"] += 1
                            logger.exception("[2GIS] Не удалось разобрать карточку №%d", index + 1)
                            trace.event("card.parse", "failed", index=index, reason="parse_error")
                            continue
                        if not item:
                            self.stats["unrecognized_cards"] += 1
                            trace.event("card.parse", "skipped", index=index, reason="empty")
                            continue
                        key = item.source_id or item.source_url or f"{item.name}|{item.address}"
                        if key in processed:
                            self.stats["duplicate_count"] += 1
                            trace.event("card.deduplicate", "skipped", index=index, key=key)
                            continue
                        processed.add(key)
                        self.stats["unique_cards"] = len(processed)
                        trace.event("card.parse", item="identified", index=index, key=key, name=item.name)
                        full_key = f"{self.source}:id:{item.source_id}" if item.source_id else None
                        if full_key and full_key in known_keys:
                            self.stats["resume_skipped"] += 1
                            trace.event("resume.skip", "skipped", key=full_key, name=item.name)
                            continue
                        try:
                            item = self._enrich_from_detail(detail_page, item)
                        except PlaywrightTimeoutError:
                            self.stats["detail_failed"] += 1
                            logger.warning("[2GIS] Тайм-аут страницы организации: %s", item.source_url)
                            trace.event("detail.extract", "timeout", url=item.source_url)
                        except CollectorBlocked:
                            raise
                        except PlaywrightError as exc:
                            self.stats["detail_failed"] += 1
                            logger.warning("[2GIS] Не удалось получить детали: %s (%s)", item.name, exc)
                            trace.event("detail.extract", "failed", name=item.name, error=str(exc))
                        present = [
                            field for field in ("name", "address", "phone", "website", "category")
                            if getattr(item, field)
                        ]
                        missing = [
                            field for field in ("name", "address", "phone", "website", "category")
                            if not getattr(item, field)
                        ]
                        logger.info(
                            "[2GIS] Данные: %s | заполнено %d/5%s",
                            item.name or "Без названия",
                            len(present),
                            f" | нет: {', '.join(missing)}" if missing else "",
                        )
                        trace.event(
                            "detail.extract",
                            fields_present=present,
                            fields_missing=missing,
                            completeness=f"{len(present)}/5",
                        )
                        yielded += 1
                        self.stats["yielded"] = yielded
                        yield item
                        time.sleep(self.settings.request_delay)
                    if yielded >= limit or not self._load_more(page, processed):
                        trace.event("search.pagination", "stop", cards=count, unique=len(processed),
                                    yielded=yielded)
                        break
                if total_cards_seen == 0:
                    trace.capture_page(page, "no_results")
                    trace.event("search.results", "failed", reason="no_cards", total_cards_seen=total_cards_seen)
                    text = page.locator("body").inner_text(timeout=2000).casefold()
                    empty_markers = ("ничего не найдено", "ничего не нашлось",
                                     "нет результатов по запросу", "no results found", "nothing found")
                    if any(marker in text for marker in empty_markers):
                        raise CollectorNoResults(f"No cards found for {city} / {query}")
                    raise CollectorUnrecognizedResults(
                        "2GIS page has no recognized cards or explicit empty-results message"
                    )
                self.stats["cards_seen"] = total_cards_seen
                self.stats["unique_cards"] = len(processed)
                if total_cards_seen and not processed:
                    trace.event("search.results", "failed", reason="cards_unrecognized",
                                total_cards_seen=total_cards_seen, parse_failed=self.stats["parse_failed"])
                    raise CollectorUnrecognizedResults(
                        "2GIS result cards were present but none could be parsed"
                    )
                trace.event("search.results", **self.stats)
                logger.info(
                    "[2GIS] Результат: найдено карточек %d, новых %d, пропущено ранее %d, ошибок разбора %d",
                    len(processed),
                    yielded,
                    self.stats["resume_skipped"],
                    self.stats["parse_failed"],
                )
            except PlaywrightTimeoutError as exc:
                trace.capture_page(page, "timeout")
                trace.event("collector", "failed", error=str(exc))
                raise RuntimeError(f"2GIS timeout: {exc}") from exc
            except Exception as exc:
                trace.event("collector", "failed", error=str(exc))
                raise
            finally:
                detail_page.close()
                browser.close()
                trace.event("browser.close")

    def _goto_with_retry(self, page, url):
        delays = (1, 3, 7)
        last_error = None
        for attempt, delay in enumerate(delays, start=1):
            try:
                self.stats["network_requested"] = True
                response = page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self.settings.timeout_ms,
                )
                self.stats["http_status"] = response.status if response else None
                self.stats["final_url"] = page.url
                if response and 500 <= response.status < 600 and attempt < len(delays):
                    logger.warning(
                        "[2GIS] Сервер вернул HTTP %d, повтор %d/%d через %d с",
                        response.status, attempt, len(delays) - 1, delay,
                    )
                    time.sleep(delay)
                    continue
                if response and 500 <= response.status < 600:
                    raise CollectorTransientError(
                        f"2GIS HTTP {response.status} persists after bounded retries"
                    )
                return response
            except PlaywrightTimeoutError as exc:
                last_error = exc
                if attempt == len(delays):
                    raise
                logger.warning(
                    "[2GIS] Тайм-аут запроса, повтор %d/%d через %d с: %s",
                    attempt, len(delays) - 1, delay, url,
                )
                time.sleep(delay)
            except PlaywrightError as exc:
                last_error = exc
                if attempt == len(delays):
                    raise
                logger.warning(
                    "[2GIS] Ошибка запроса, повтор %d/%d через %d с: %s",
                    attempt, len(delays) - 1, delay, exc,
                )
                time.sleep(delay)
        raise last_error

    def _check_http_response(self, response, page=None, trace=None):
        if response is None:
            return
        self.stats["http_status"] = response.status
        if page is not None:
            self.stats["final_url"] = page.url
        if response.status in (403, 429):
            if trace and page is not None:
                trace.capture_page(page, "blocked")
            raise CollectorBlocked(
                f"HTTP {response.status} detected", reason=f"http_{response.status}"
            )

    def _check_block(self, page):
        current_url = page.url.lower()

        if "captcha.2gis.ru" in current_url or "/captcha" in current_url:
            self.stats["captcha_detected"] = True
            raise CollectorBlocked(
                "2GIS CAPTCHA redirect detected", reason="captcha"
            )

        try:
            status = page.evaluate(
                "() => document.body ? document.body.innerText : ''"
            ).lower()
        except Exception:
            status = ""

        markers = (
            "captcha",
            "robot check",
            "докажите, что вы не робот",
            "подтвердите, что вы не робот",
        )

        if any(marker in status for marker in markers):
            self.stats["captcha_detected"] = True
            raise CollectorBlocked(
                "2GIS CAPTCHA detected in page content", reason="captcha"
            )

    def _parse_card(self, card, city, query):
        try:
            text = card.inner_text(timeout=1500)
        except PlaywrightTimeoutError:
            return None

        if not text.strip():
            return None

        href = card.get_attribute("href")
        href = urljoin("https://2gis.ru", href) if href else None

        name = text.splitlines()[0].strip()

        return Organization(
            source=self.source,
            source_id=self._source_id(href),
            source_url=href,
            name=name,
            city=city,
            requested_country=getattr(self.settings, "country", "Россия"),
            requested_city=city,
            search_query=query,
        )

    def _enrich_from_detail(self, page, item):
        if not item.source_url:
            return item
        response = self._goto_with_retry(page, item.source_url)
        self._check_http_response(response, page)
        self._check_block(page)
        # Contact rows may hydrate after DOMContentLoaded. Wait for card
        # semantics, then allow the contact links to settle.
        try:
            page.locator(self.selectors["address"]).first.wait_for(state="attached", timeout=5000)
        except PlaywrightTimeoutError:
            pass
        page.wait_for_timeout(600)
        return self._extract_detail(page, item)

    def _extract_detail(self, page, item):
        def text(selector):
            locator = page.locator(selector).first
            if not locator.count():
                return None
            try:
                return locator.inner_text(timeout=800).strip() or None
            except PlaywrightTimeoutError:
                return None

        phone_link = page.locator("a[href^='tel:']").first
        if phone_link.count():
            item.phone = phone_link.get_attribute("href").removeprefix("tel:")
        address_locator = page.locator(self.selectors["address"]).first
        if address_locator.count():
            try:
                # The /geo/ link contains the street, while the surrounding
                # contact row contains the locality. The latter is essential
                # for strict Lead Hunter city validation.
                item.address = address_locator.evaluate(r"""
                    element => {
                      const row = element.closest('[data-divider]');
                      return ((row && row.innerText) || element.innerText || element.textContent || '')
                        .replace(/\s+/g, ' ').trim() || null;
                    }
                """)
            except PlaywrightError:
                item.address = text(self.selectors["address"])
        try:
            item.detected_city = page.evaluate("""
                () => {
                  const visit = value => {
                    if (!value) return null;
                    if (Array.isArray(value)) {
                      for (const item of value) { const found = visit(item); if (found) return found; }
                      return null;
                    }
                    if (typeof value !== 'object') return null;
                    if (value.addressLocality) return String(value.addressLocality);
                    if (value.address) {
                      const found = visit(value.address); if (found) return found;
                    }
                    for (const child of Object.values(value)) {
                      const found = visit(child); if (found) return found;
                    }
                    return null;
                  };
                  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
                    try { const found = visit(JSON.parse(script.textContent)); if (found) return found; }
                    catch (_) {}
                  }
                  return null;
                }
            """)
        except Exception:
            item.detected_city = None
        if not item.detected_city:
            aliases = configured_aliases(
                getattr(self.settings, "locations", None),
                item.requested_country or "Россия",
                item.requested_city or item.city or "",
            )
            item.detected_city = detect_city_from_address(
                item.address, item.requested_city or item.city, aliases
            )
        item.category = text(self.selectors["category"])
        external_links = page.locator(self.selectors["website"])
        for index in range(external_links.count()):
            link = external_links.nth(index)
            try:
                label = link.inner_text(timeout=800).strip()
            except PlaywrightTimeoutError:
                continue
            candidate = extract_business_website_from_contact(
                link.get_attribute("href"), label
            )
            if candidate:
                item.website = candidate
                item.website_source = "2gis"
                break
        return item

    @staticmethod
    def _source_id(href):
        if not href:
            return None
        parts = [part for part in urlsplit(href).path.split("/") if part]
        if "firm" in parts:
            index = parts.index("firm")
            return parts[index + 1] if len(parts) > index + 1 else None
        return parts[-1] if parts else None

    def _current_card_keys(self, page):
        hrefs = page.locator(self.selectors["card"]).evaluate_all(
            "elements => elements.map(element => element.getAttribute('href')).filter(Boolean)"
        )
        return {
            self._source_id(urljoin("https://2gis.ru", href)) or href
            for href in hrefs
        }

    def _wait_for_new_cards(self, page, processed, timeout_ms=6000):
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            self._check_block(page)
            if self._current_card_keys(page) - processed:
                return True
            page.wait_for_timeout(250)
        return False

    def _load_more(self, page, processed):
        """Advance the 2GIS results panel and detect new virtualized cards.

        2GIS currently keeps the document itself fixed and clips a tall result
        list inside an overflow-hidden panel. Scrolling the last card into view
        therefore does nothing, and the DOM can keep exactly 12 card links even
        while their contents change. Progress is detected by source ids rather
        than by locator count.
        """
        for _ in range(4):
            state = page.evaluate("""
                selector => {
                  const cards = Array.from(document.querySelectorAll(selector));
                  if (!cards.length) return { moved: false, atEnd: true };
                  let node = cards[cards.length - 1];
                  let panel = null;
                  while (node) {
                    const rect = node.getBoundingClientRect();
                    if (
                      node.scrollHeight > node.clientHeight + 50 &&
                      node.clientHeight > 100 &&
                      rect.bottom > 0 && rect.top < window.innerHeight
                    ) {
                      panel = node;
                      break;
                    }
                    node = node.parentElement;
                  }
                  if (!panel) return { moved: false, atEnd: true };
                  const before = panel.scrollTop;
                  const maximum = Math.max(0, panel.scrollHeight - panel.clientHeight);
                  panel.scrollTop = Math.min(
                    maximum,
                    before + Math.max(500, Math.round(panel.clientHeight * 0.85))
                  );
                  return {
                    moved: panel.scrollTop > before,
                    atEnd: panel.scrollTop >= maximum,
                    before,
                    after: panel.scrollTop,
                    maximum,
                  };
                }
            """, self.selectors["card"])
            page.wait_for_timeout(550)
            self._check_block(page)
            if self._current_card_keys(page) - processed:
                return True
            if not state.get("moved") and state.get("atEnd"):
                break

        button = page.get_by_role("button", name="Следующая").first
        if button.count() and not button.is_disabled():
            button.click()
            if self._wait_for_new_cards(page, processed):
                self._search_page = getattr(self, "_search_page", 1) + 1
                return True

        # The current desktop UI may render a clipped twelve-card page without
        # a usable next button. 2GIS exposes the same search pages through its
        # normal /page/N route, so keep navigation inside Playwright and advance
        # deterministically instead of treating 12 as the end of all results.
        search_url = getattr(self, "_search_url", None)
        if not search_url:
            return False
        next_page = getattr(self, "_search_page", 1) + 1
        response = self._goto_with_retry(page, f"{search_url}/page/{next_page}")
        if response and response.status >= 400:
            return False
        if self._wait_for_new_cards(page, processed):
            self._search_page = next_page
            logger.info("[2GIS] Загружена страница результатов %d", next_page)
            return True
        return False
