import hashlib
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from app.db.database import Database
from app.db.models import Organization
from app.utils.normalization import normalize_business_website
from app.website.analyzer import WebsiteAnalyzer


@dataclass
class SavedSiteCheck:
    organization_id: int
    organization: Organization


def _analysis_url(raw_url, normalized):
    """Keep an explicitly requested HTTP scheme for sites that have no TLS."""
    raw = urlsplit(str(raw_url).strip())
    parsed = urlsplit(normalized)
    if raw.scheme.casefold() == "http":
        return urlunsplit(("http", parsed.netloc, parsed.path, parsed.query, ""))
    return normalized


def _save_analysis(settings, organization, verify_ownership):
    analysis = WebsiteAnalyzer(settings).analyze(
        organization, verify_ownership=verify_ownership
    )
    organization.apply(analysis)
    database = Database(settings.database_path)
    try:
        database.initialize()
        organization_id, _ = database.save_organization(organization)
    finally:
        database.close()
    return SavedSiteCheck(organization_id, organization)


def analyze_url(settings, url):
    """Run a technical site check without claiming organization ownership."""
    normalized = normalize_business_website(url)
    if not normalized:
        raise ValueError("Введите URL самостоятельного сайта, например https://example.com")
    host = (urlsplit(normalized).hostname or "сайт").removeprefix("www.")
    source_id = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]
    organization = Organization(
        source="manual",
        source_id=f"manual-{source_id}",
        name=f"Проверка сайта · {host}",
        category="Ручная техническая проверка — не организация из 2ГИС",
        website=_analysis_url(url, normalized),
        website_source="manual",
        search_query="Ручная проверка URL",
    )
    return _save_analysis(settings, organization, verify_ownership=False)


def analyze_demo(settings, url):
    """Run the complete analyzer against the bundled, explicitly fake site."""
    # The bundled page is served locally: no public DNS service is needed.
    parsed = urlsplit(str(url))
    normalized = normalize_business_website(url)
    if (parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
            and not parsed.username and not parsed.password):
        normalized = str(url)
    if not normalized:
        raise ValueError("Не удалось подготовить адрес DEMO-страницы")
    organization = Organization(
        source="demo",
        source_id="DEMO-site-check-v1",
        name="DEMO Стоматология Учебная",
        city="DEMO",
        requested_country="DEMO",
        requested_city="DEMO",
        detected_city="DEMO",
        location_match=True,
        category="DEMO · учебная запись, не данные 2ГИС",
        address="DEMO · вымышленный адрес",
        phone="+7 000 000-00-00",
        website=_analysis_url(url, normalized),
        website_source="demo",
        search_query="DEMO · встроенный сценарий",
    )
    return _save_analysis(settings, organization, verify_ownership=True)
