import csv
import tempfile
from pathlib import Path

from app.collectors.twogis import TwoGisCollector
from app.db.database import Database
from app.export.exporter import export_csv
from app.utils.normalization import domain_from_url, normalize_phone, normalize_url, record_key


def run_self_test(settings, trace):
    checks = {}
    checks["normalize_phone"] = normalize_phone("8 (918) 123-45-67") == "79181234567"
    checks["normalize_url"] = normalize_url("http://www.example.ru/") == "https://example.ru"
    checks["domain"] = domain_from_url("https://www.example.ru/path") == "example.ru"
    trace.event("selftest.normalization", status="ok" if all(checks.values()) else "failed", checks=checks)

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        database = Database(root / "control.sqlite3")
        database.initialize()
        job = database.start_job("2gis", "Краснодар", "контроль", 1)

        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page()
                page.set_content("""
                  <a href="/krasnodar/firm/700000000000001">Контрольная компания</a>
                """)
                collector = TwoGisCollector(settings)
                organization = collector._parse_card(
                    page.locator("a[href*='/firm/']").first, "Краснодар", "контроль"
                )
                page.set_content("""
                  <div class="address">Краснодар, ул. Тестовая, 1</div>
                  <div class="category">Металлоконструкции</div>
                  <a href="tel:+79181234567">Позвонить</a>
                  <a href="https://www.control-example.ru/">control-example.ru</a>
                """)
                organization = collector._extract_detail(page, organization)
                browser.close()
        except Exception as exc:
            trace.event("selftest.browser", "failed", error=str(exc))
            database.close()
            raise RuntimeError(
                "Playwright/Chromium control test failed. Run: playwright install chromium"
            ) from exc

        trace.event("selftest.browser", source_id=organization.source_id, name=organization.name,
                    phone=organization.phone, website=organization.website)
        key = record_key(organization.source, organization.source_id, organization.source_url,
                         organization.name, organization.phone, organization.address)
        database.save_organization(organization)
        database.mark_item(job["id"], key)
        db_ok = database.item_done(job["id"], key) and len(database.organizations()) == 1
        trace.event("selftest.database", status="ok" if db_ok else "failed", key=key)

        output = root / "control.csv"
        export_csv(database.organizations(), output)
        with output.open(encoding="utf-8-sig", newline="") as source:
            exported = list(csv.DictReader(source))
        export_ok = len(exported) == 1 and exported[0]["name"] == "Контрольная компания"
        trace.event("selftest.export", status="ok" if export_ok else "failed",
                    rows=len(exported), name=exported[0]["name"] if exported else None)
        database.close()

    if not all(checks.values()) or not db_ok or not export_ok:
        raise RuntimeError("Control test failed; inspect the debug trace")
    trace.event("selftest.finish", status="ok")
