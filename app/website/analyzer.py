import re
import threading
import time
from pathlib import Path
from uuid import uuid4
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError, sync_playwright

from app.leads.scorer import calculate_lead_score
from app.leads.website_verifier import (
    WebsiteEvidence,
    WebsiteVerification,
    WebsiteStatus,
    verify_business_website,
)
from app.website.crawler import crawl_internal_pages
from app.website.mobile import analyze_mobile
from app.website.scoring import calculate_website_score
from app.website.technology import analyze_technology
from app.website.rendering import wait_for_render
from app.website.usability import analyze_presentation, ASSESSMENT_VERSION


_ANALYSIS_SLOTS = threading.BoundedSemaphore(3)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class WebsiteAnalysis:
    website_status: str
    website_confidence: float | None = None
    website_verification_reasons: list[str] = field(default_factory=list)
    website_score: int | None = None
    is_one_page: bool | None = None
    page_count: int | None = None
    https_enabled: bool | None = None
    status_code: int | None = None
    final_url: str | None = None
    page_title: str | None = None
    has_viewport: bool | None = None
    mobile_friendly: bool | None = None
    responsive: bool | None = None
    load_time: float | None = None
    js_errors: int | None = None
    broken_links: int | None = None
    forms_count: int | None = None
    images_count: int | None = None
    internal_links: int | None = None
    external_links: int | None = None
    old_technologies: list[str] = field(default_factory=list)
    modern_html: bool | None = None
    website_problems: list[str] = field(default_factory=list)
    lead_score: int | None = None
    lead_priority: str | None = None
    lead_reasons: list[str] = field(default_factory=list)
    website_analyzed_at: str = field(default_factory=_now)
    website_analysis_error: str | None = None
    usability_metrics: dict | None = None
    website_screenshots: dict = field(default_factory=dict)
    assessment_version: int = ASSESSMENT_VERSION
    redesign_status: str = "INSUFFICIENT_DATA"


class WebsiteAnalyzer:
    def __init__(self, settings):
        self.settings = settings
        self.options = settings.website
        self.timeout_ms = int(self.options.get("timeout_ms", 15000))
        self.max_pages = max(1, int(self.options.get("max_pages", 10)))
        self.performance_good_seconds = float(self.options.get("performance_good_seconds", 3.0))

    def _launch_browser(self, chromium):
        options = {"headless": bool(self.settings.headless)}
        if self.settings.browser_executable_path:
            options["executable_path"] = self.settings.browser_executable_path
        return chromium.launch(**options)

    def analyze(self, organization, verify_ownership=True) -> WebsiteAnalysis:
        if not organization.website:
            return WebsiteAnalysis(WebsiteStatus.NO_WEBSITE.value)
        with _ANALYSIS_SLOTS:
            try:
                return self._analyze_with_browser(organization, verify_ownership)
            except Exception as exc:
                return WebsiteAnalysis(
                    WebsiteStatus.WEBSITE_BLOCKED.value,
                    website_analysis_error=f"{exc.__class__.__name__}: {exc}",
                )

    def _analyze_with_browser(self, organization, verify_ownership=True) -> WebsiteAnalysis:
        desktop = self.options.get("desktop_viewport") or {"width": 1920, "height": 1080}
        with sync_playwright() as playwright:
            browser = self._launch_browser(playwright.chromium)
            page = browser.new_page(viewport={
                "width": int(desktop.get("width", 1920)),
                "height": int(desktop.get("height", 1080)),
            })
            javascript_errors = []
            page.on("pageerror", lambda error: javascript_errors.append(str(error)))
            try:
                started = time.perf_counter()
                response = self._goto_with_http_fallback(page, organization.website)
                load_time = round(time.perf_counter() - started, 3)
                status_code = response.status if response else None
                final_url = page.url
                if status_code is not None and status_code >= 400:
                    return WebsiteAnalysis(
                        WebsiteStatus.WEBSITE_BLOCKED.value,
                        status_code=status_code,
                        final_url=final_url,
                        load_time=load_time,
                        js_errors=len(javascript_errors),
                        website_analysis_error=f"HTTP {status_code}",
                    )
                wait_for_render(page)
                homepage = self._homepage_data(page)
                if self._looks_blocked(homepage["text"]):
                    return WebsiteAnalysis(
                        WebsiteStatus.WEBSITE_BLOCKED.value,
                        status_code=status_code,
                        final_url=final_url,
                        page_title=homepage["title"],
                        load_time=load_time,
                        website_analysis_error="Страница заблокирована или требует CAPTCHA",
                    )
                evidence = WebsiteEvidence(
                    final_url=final_url,
                    title=homepage["title"],
                    og_title=homepage["og_title"],
                    text=homepage["text"],
                    schema_text=homepage["schema_text"],
                    emails=homepage["emails"],
                )
                if (organization.source == "demo"
                        and urlsplit(organization.website).hostname == "127.0.0.1"
                        and urlsplit(final_url).hostname == "127.0.0.1"):
                    verification = WebsiteVerification(
                        WebsiteStatus.WEBSITE_VERIFIED, 1.0,
                        ["DEMO: локальная учебная страница; принадлежность реальной организации не проверялась"],
                    )
                elif verify_ownership:
                    verification = verify_business_website(
                        organization, organization.website, evidence,
                        require_contacts=organization.website_source == "web_search",
                    )
                    if not verification.verified and organization.website_source == "web_search":
                        verification = self._verify_contact_page(
                            browser, organization, homepage, evidence, verification
                        )
                else:
                    verification = WebsiteVerification(
                        WebsiteStatus.WEBSITE_UNCERTAIN,
                        None,
                        ["Выполнена техническая проверка URL; принадлежность организации не подтверждалась"],
                    )
                base = WebsiteAnalysis(
                    verification.status.value,
                    website_confidence=verification.confidence,
                    website_verification_reasons=verification.reasons,
                    status_code=status_code,
                    final_url=final_url,
                    page_title=homepage["title"],
                    https_enabled=urlsplit(final_url).scheme.casefold() == "https",
                    load_time=load_time,
                    js_errors=len(javascript_errors),
                    forms_count=homepage["forms_count"],
                    images_count=homepage["images_count"],
                    website_analysis_error="",
                )
                if verify_ownership and not verification.verified:
                    return base

                technology = analyze_technology(page)
                base.usability_metrics = analyze_presentation(page)
                self._capture(page, base, "desktop")
                mobile_page = browser.new_page()
                try:
                    mobile = analyze_mobile(
                        mobile_page, final_url,
                        self.options.get("mobile_viewport") or {"width": 390, "height": 844},
                        self.timeout_ms,
                    )
                    mobile_text = mobile_page.locator("body").inner_text(timeout=2000)
                    if self._looks_blocked(mobile_text) or mobile.measured_text_count < 3:
                        raise RuntimeError("Недостаточно содержимого для мобильной проверки")
                    base.has_viewport = mobile.has_viewport
                    base.mobile_friendly = mobile.mobile_friendly
                    base.responsive = mobile.responsive
                    base.usability_metrics.update({
                        "mobile_measured": True, "mobile_overflow": mobile.horizontal_overflow,
                        "mobile_small_text_ratio": mobile.small_text_ratio,
                    })
                    self._capture(mobile_page, base, "mobile")
                except Exception as exc:
                    base.usability_metrics["mobile_measured"] = False
                    base.website_analysis_error = f"Мобильная проверка не завершена: {exc}"
                finally:
                    mobile_page.close()
                crawl = crawl_internal_pages(
                    page, final_url, homepage["hrefs"], self.max_pages, self.timeout_ms
                )
                base.is_one_page = crawl.is_one_page
                base.page_count = crawl.page_count
                base.js_errors = len(javascript_errors)
                base.broken_links = crawl.broken_links
                base.internal_links = crawl.internal_links
                base.external_links = crawl.external_links
                base.old_technologies = technology.old_technologies
                base.modern_html = technology.modern_html
                website_score = calculate_website_score(
                    base,
                    self.settings.website_scoring,
                    self.performance_good_seconds,
                )
                base.website_score = website_score.score
                base.website_problems = website_score.problems
                lead_score = calculate_lead_score(
                    base,
                    self.settings.lead_scoring,
                    self.performance_good_seconds,
                )
                base.lead_score = lead_score.score
                base.lead_priority = lead_score.priority
                base.lead_reasons = lead_score.reasons
                base.redesign_status = lead_score.redesign_status
                if not verify_ownership:
                    base.lead_score = None
                    base.lead_priority = None
                    base.lead_reasons = [
                        "Lead Score не рассчитан: нет подтверждённых данных организации"
                    ]
                    base.redesign_status = "INSUFFICIENT_DATA"
                return base
            finally:
                browser.close()

    def _capture(self, page, analysis, kind):
        directory = Path(self.settings.database_path).parent / "screenshots"
        directory.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid4().hex}-{kind}.png"
        try:
            page.screenshot(path=str(directory / filename), full_page=False, animations="disabled", timeout=5000)
            analysis.website_screenshots[kind] = filename
        except PlaywrightError:
            pass

    def _verify_contact_page(self, browser, organization, homepage, evidence, verification):
        from urllib.parse import urljoin
        host = urlsplit(evidence.final_url).hostname
        links = [urljoin(evidence.final_url, href) for href in homepage["hrefs"] if href
                 and re.search(r"contact|kontakt|kontakty|about|контакт", href, re.I)]
        contact_page = browser.new_page()
        try:
            for url in list(dict.fromkeys(links))[:2]:
                if urlsplit(url).hostname != host:
                    continue
                try:
                    response = contact_page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                    if (response and response.status >= 400) or urlsplit(contact_page.url).hostname != host:
                        continue
                    wait_for_render(contact_page)
                    data = self._homepage_data(contact_page)
                    evidence.text = (evidence.text or "") + "\n" + data["text"]
                    verification = verify_business_website(organization, organization.website, evidence, require_contacts=True)
                    if verification.verified:
                        break
                except PlaywrightError:
                    continue
        finally:
            contact_page.close()
        return verification

    def _goto_with_http_fallback(self, page, website):
        try:
            return page.goto(website, wait_until="domcontentloaded", timeout=self.timeout_ms)
        except (PlaywrightTimeoutError, PlaywrightError) as first_error:
            parsed = urlsplit(website)
            if parsed.scheme.casefold() != "https":
                raise
            fallback = urlunsplit(("http", parsed.netloc, parsed.path, parsed.query, ""))
            try:
                return page.goto(fallback, wait_until="domcontentloaded", timeout=self.timeout_ms)
            except (PlaywrightTimeoutError, PlaywrightError):
                raise first_error

    @staticmethod
    def _homepage_data(page):
        values = page.evaluate(r"""
            () => {
              const bodyText = document.body ? document.body.innerText.slice(0, 250000) : '';
              const schema = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
                .map(item => item.textContent || '').join('\n').slice(0, 100000);
              const emailPattern = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/ig;
              return {
                title: document.title || null,
                ogTitle: document.querySelector('meta[property="og:title"]')?.content || null,
                text: bodyText + '\\n' + Array.from(document.querySelectorAll('a[href^="tel:"]'))
                  .map(a => a.getAttribute('href').slice(4)).join('\\n'),
                schemaText: schema,
                emails: Array.from(new Set((bodyText.match(emailPattern) || []).map(x => x.toLowerCase()))),
                hrefs: Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href')),
                formsCount: document.forms.length,
                imagesCount: document.images.length,
              };
            }
        """)
        return {
            "title": values["title"],
            "og_title": values["ogTitle"],
            "text": values["text"],
            "schema_text": values["schemaText"],
            "emails": values["emails"],
            "hrefs": values["hrefs"],
            "forms_count": int(values["formsCount"]),
            "images_count": int(values["imagesCount"]),
        }

    @staticmethod
    def _looks_blocked(text: str) -> bool:
        normalized = (text or "").casefold()
        markers = (
            "captcha", "проверка, что вы не робот", "подтвердите, что вы не робот",
            "access denied", "доступ запрещен",
        )
        return any(marker in normalized for marker in markers)
