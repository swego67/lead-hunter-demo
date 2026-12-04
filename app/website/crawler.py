from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit


PRIORITY_PATHS = ("/", "/about", "/services", "/contacts", "/catalog", "/products")
NON_HTML_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".pdf", ".zip",
    ".rar", ".css", ".js", ".xml", ".json", ".mp4", ".mp3", ".woff", ".woff2",
}


@dataclass
class LinkStructure:
    internal_urls: list[str] = field(default_factory=list)
    external_urls: list[str] = field(default_factory=list)
    anchor_links: int = 0

    @property
    def page_count(self) -> int:
        return max(1, len(self.internal_urls))

    @property
    def is_one_page(self) -> bool:
        return self.page_count == 1


@dataclass
class CrawlResult:
    pages: list[str]
    broken_links: int
    internal_links: int
    external_links: int
    is_one_page: bool

    @property
    def page_count(self) -> int:
        return len(self.pages)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").casefold().removeprefix("www.")


def _canonical_page_url(base_url: str, href: str | None) -> tuple[str | None, bool]:
    if not href or href.startswith(("mailto:", "tel:", "javascript:", "data:")):
        return None, False
    joined = urljoin(base_url, href)
    defragmented, fragment = urldefrag(joined)
    parsed = urlsplit(defragmented)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None, bool(fragment)
    if any(parsed.path.casefold().endswith(extension) for extension in NON_HTML_EXTENSIONS):
        return None, bool(fragment)
    path = parsed.path.rstrip("/") or "/"
    canonical = urlunsplit((parsed.scheme, parsed.netloc.casefold(), path, "", ""))
    return canonical, bool(fragment)


def analyze_link_structure(home_url: str, hrefs) -> LinkStructure:
    home, _ = _canonical_page_url(home_url, home_url)
    internal = {home} if home else set()
    external = set()
    anchors = 0
    for href in hrefs or []:
        candidate, has_fragment = _canonical_page_url(home_url, href)
        if has_fragment and candidate == home:
            anchors += 1
        if not candidate:
            continue
        if _host(candidate) == _host(home_url):
            internal.add(candidate)
        else:
            external.add(candidate)
    return LinkStructure(sorted(internal), sorted(external), anchors)


def is_one_page(home_url: str, hrefs) -> bool:
    return analyze_link_structure(home_url, hrefs).is_one_page


def detect_one_page(home_url: str, hrefs) -> bool:
    """Backward-friendly explicit name for unit and integration callers."""
    return is_one_page(home_url, hrefs)


def prioritize_urls(home_url: str, hrefs, max_pages: int) -> list[str]:
    structure = analyze_link_structure(home_url, hrefs)
    by_path = {urlsplit(url).path.rstrip("/") or "/": url for url in structure.internal_urls}
    prioritized = [by_path[path] for path in PRIORITY_PATHS if path in by_path]
    prioritized.extend(url for url in structure.internal_urls if url not in prioritized)
    return prioritized[:max(1, int(max_pages))]


def crawl_internal_pages(page, home_url: str, hrefs, max_pages: int, timeout_ms: int) -> CrawlResult:
    structure = analyze_link_structure(home_url, hrefs)
    candidates = prioritize_urls(home_url, hrefs, max_pages)
    home, _ = _canonical_page_url(home_url, home_url)
    pages = [home or home_url]
    broken = 0
    for url in candidates:
        if url == home or len(pages) >= max_pages:
            continue
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            if response and response.status >= 400:
                if response.status in (404, 410):
                    broken += 1
                continue
            pages.append(page.url)
        except Exception:
            # A timeout / blocked request is not a confirmed broken link.
            continue
    return CrawlResult(
        pages=pages,
        broken_links=broken,
        internal_links=len(structure.internal_urls),
        external_links=len(structure.external_urls),
        is_one_page=structure.is_one_page,
    )
