"""Technical site measurement using the inherited rules and public-only transport."""
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit

from .outbound import GuardedBrowser,PublicFetcher,target_url


def measure_fixture(url,directory):
    """Only the bundled localhost page; runs in the same bounded worker as URLs."""
    from app.config import Settings
    from app.site_check import analyze_demo
    parsed=urlsplit(url)
    if parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or parsed.path!='/fixture-site/' or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Разрешён только встроенный учебный образец')
    directory=Path(directory)
    settings=Settings(database_path=directory/'analysis.sqlite3',log_path=directory/'analysis.log',debug_dir=directory/'debug')
    settings.website.update(max_pages=2,search_enabled=False,timeout_ms=10_000)
    settings.prepare_directories()
    org=analyze_demo(settings,url).organization
    if org.website_analysis_error or org.website_score is None:
        raise ValueError('Не удалось измерить учебный образец')
    return {'scope':'local_fixture','state':'completed','label':'Измерения локального тестового образца, не сайта этой компании',
            'website_score':org.website_score,'lead_score':org.lead_score,'problems':org.website_problems or [],
            'screenshots':org.website_screenshots or {},'measured_at':org.website_analyzed_at,
            'external_network_requested':False,'cost':0}


def clean_url(raw):
    try:
        url,_,_ = target_url(raw)
        p = urlsplit(url)
        return urlunsplit((p.scheme,p.netloc,p.path,"",""))
    except ValueError:
        return ""


def measure_site(url,directory,*,fetcher=None):
    from app.config import Settings
    from app.db.models import Organization
    from app.website.analyzer import WebsiteAnalyzer

    fetcher = fetcher if fetcher is not None else PublicFetcher()
    class PublicAnalyzer(WebsiteAnalyzer):
        def _launch_browser(self,chromium):
            browser = chromium.launch(headless=True,chromium_sandbox=True,proxy={"server":"http://127.0.0.1:9"},args=[
                "--proxy-bypass-list=<-loopback>","--disable-quic",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking",
            ])
            return GuardedBrowser(browser,fetcher)
        def _goto_with_http_fallback(self,page,website):
            # No silent downgrade from HTTPS, no automatic second navigation.
            return page.goto(website,wait_until="domcontentloaded",timeout=self.timeout_ms)

    directory = Path(directory)
    settings = Settings(database_path=directory/"technical.sqlite3",log_path=directory/"technical.log",debug_dir=directory/"debug")
    settings.website.update(max_pages=2,search_enabled=False,timeout_ms=8000)
    result = PublicAnalyzer(settings).analyze(Organization(source="manual",name="Техническая проверка URL",
                                            website=url,website_source="manual"),verify_ownership=False)
    stats = fetcher.stats()
    usability = result.usability_metrics or {}
    rendered = bool(usability.get("rendered"))
    mobile = bool(usability.get("mobile_measured"))
    complete = rendered and mobile and not result.website_analysis_error and not stats["blocked"] and not stats["failures"]
    state = "completed" if complete else "partial" if rendered or result.website_screenshots else "failed"
    error = "" if complete else "Проверка неполная: часть ресурсов или измерений недоступна" if state=="partial" else "Не удалось измерить сайт: проверьте доступность, TLS и отсутствие блокировки/CAPTCHA"
    if stats["blocked"]:
        error = "Запросы остановлены ограничениями сетевого доступа или ресурсов; проверка неполная"
    return {"scope":"external_url","label":"Техническая проверка URL; принадлежность компании не подтверждалась",
            "state":state,"analyzed_url":clean_url(url),"final_url":clean_url(result.final_url or ""),
            "website_score":result.website_score if complete else None,"lead_score":None,
            "lead_reasons":["Lead Score не рассчитан: принадлежность сайта компании не подтверждена"],
            "problems":(result.website_problems or [])[:30],"screenshots":result.website_screenshots or {},
            "measured_at":result.website_analyzed_at,"assessment_version":result.assessment_version,
            "metrics":{key:getattr(result,key) for key in ("status_code","https_enabled","has_viewport","mobile_friendly",
                       "responsive","load_time","page_count","broken_links","js_errors")},
            "rendered":rendered,"mobile_measured":mobile,"network":stats,"error":error,
            "usability_metrics":usability,
            "external_network_requested":stats["connections"]>0,"cost":0}
