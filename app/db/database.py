import sqlite3
import json
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from app.db.models import Organization
from app.utils.normalization import normalize_business_website, normalize_phone, record_key


JSON_FIELDS = {
    "usability_metrics", "website_screenshots", "website_search_notes",
    "website_verification_reasons",
    "old_technologies",
    "website_problems",
    "lead_reasons",
}
BOOL_FIELDS = {
    "location_match",
    "is_one_page",
    "https_enabled",
    "has_viewport",
    "mobile_friendly",
    "responsive",
    "modern_html",
}
ANALYSIS_FIELDS = {
    "usability_metrics", "website_screenshots", "assessment_version", "redesign_status",
    "website_confidence",
    "website_verification_reasons",
    "website_score",
    "is_one_page",
    "page_count",
    "https_enabled",
    "status_code",
    "final_url",
    "page_title",
    "has_viewport",
    "mobile_friendly",
    "responsive",
    "load_time",
    "js_errors",
    "broken_links",
    "forms_count",
    "images_count",
    "internal_links",
    "external_links",
    "old_technologies",
    "modern_html",
    "website_problems",
    "lead_score",
    "lead_priority",
    "lead_reasons",
    "website_analyzed_at",
    "website_analysis_error",
}
ORGANIZATION_FIELDS = tuple(field.name for field in fields(Organization))
MIGRATION_COLUMNS = {
    "usability_metrics": "TEXT", "website_screenshots": "TEXT",
    "assessment_version": "INTEGER", "redesign_status": "TEXT",
    "website_source": "TEXT", "website_search_notes": "TEXT",
    "requested_country": "TEXT",
    "requested_city": "TEXT",
    "detected_city": "TEXT",
    "location_match": "INTEGER",
    "website_status": "TEXT",
    "website_confidence": "REAL",
    "website_verification_reasons": "TEXT",
    "website_score": "INTEGER",
    "is_one_page": "INTEGER",
    "page_count": "INTEGER",
    "https_enabled": "INTEGER",
    "status_code": "INTEGER",
    "final_url": "TEXT",
    "page_title": "TEXT",
    "has_viewport": "INTEGER",
    "mobile_friendly": "INTEGER",
    "responsive": "INTEGER",
    "load_time": "REAL",
    "js_errors": "INTEGER",
    "broken_links": "INTEGER",
    "forms_count": "INTEGER",
    "images_count": "INTEGER",
    "internal_links": "INTEGER",
    "external_links": "INTEGER",
    "old_technologies": "TEXT",
    "modern_html": "INTEGER",
    "website_problems": "TEXT",
    "lead_score": "INTEGER",
    "lead_priority": "TEXT",
    "lead_reasons": "TEXT",
    "website_analyzed_at": "TEXT",
    "website_analysis_error": "TEXT",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


CONTACT_STATUSES = (
    "Не связывались", "Не дозвонились", "Перезвонить позже", "Заинтересован",
    "Думает над предложением", "Отказался", "Договорились о встрече", "Сделка заключена",
)

BUSINESS_FIELDS = (
    "source_id", "source_url", "name", "city", "region", "category", "address",
    "phone", "website", "rating", "reviews_count", "search_query",
)


def safe_url(value):
    if not value:
        return None
    try:
        parts = urlsplit(value)
        hostname = parts.hostname
        if not hostname:
            return None
        host = f"[{hostname}]" if ":" in hostname else hostname
        if parts.port:
            host = f"{host}:{parts.port}"
        return urlunsplit((parts.scheme, host, parts.path, "", ""))
    except ValueError:
        return None


def _stored_website(website, source):
    # Only explicit DEMO records may point at the built-in loopback fixture.
    if source == "demo":
        try:
            parsed = urlsplit(website or "")
            if (parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
                    and not parsed.username and not parsed.password):
                return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))
        except ValueError:
            return None
    return normalize_business_website(website)


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, timeout=30)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA journal_mode = WAL")

    def close(self):
        self.connection.close()

    def initialize(self):
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS organizations (
          id INTEGER PRIMARY KEY, record_key TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
          source_id TEXT, source_url TEXT, name TEXT, city TEXT, region TEXT, category TEXT,
          address TEXT, phone TEXT, website TEXT, rating REAL, reviews_count INTEGER,
          search_query TEXT, collected_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS collection_jobs (
          id INTEGER PRIMARY KEY, source TEXT NOT NULL, city TEXT NOT NULL, query TEXT NOT NULL,
          limit_count INTEGER NOT NULL, status TEXT NOT NULL, processed_count INTEGER DEFAULT 0,
          found_count INTEGER DEFAULT 0, last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(source, city, query)
        );
        CREATE TABLE IF NOT EXISTS collection_items (
          id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES collection_jobs(id),
          item_key TEXT NOT NULL, status TEXT NOT NULL, error TEXT, processed_at TEXT,
          UNIQUE(job_id, item_key)
        );
        CREATE INDEX IF NOT EXISTS idx_collection_items_job_status
          ON collection_items(job_id, status);
        CREATE INDEX IF NOT EXISTS idx_organizations_source_city
          ON organizations(source, city);
        CREATE INDEX IF NOT EXISTS idx_organizations_name
          ON organizations(name);
        CREATE TABLE IF NOT EXISTS collection_attempts (
          id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES collection_jobs(id),
          method TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
          network_requested INTEGER NOT NULL DEFAULT 0, http_status INTEGER, final_url TEXT,
          captcha_detected INTEGER NOT NULL DEFAULT 0, outcome TEXT, error_summary TEXT,
          new_count INTEGER NOT NULL DEFAULT 0, existing_seen_count INTEGER NOT NULL DEFAULT 0,
          changed_count INTEGER NOT NULL DEFAULT 0, checkpoint_skipped_count INTEGER NOT NULL DEFAULT 0,
          duplicate_count INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_collection_attempts_job ON collection_attempts(job_id, id DESC);
        CREATE TABLE IF NOT EXISTS organization_contact_state (
          organization_id INTEGER PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'Не связывались', last_call_at TEXT, comment TEXT,
          assignee TEXT, next_contact_at TEXT, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS contact_interactions (
          id INTEGER PRIMARY KEY, organization_id INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
          status TEXT NOT NULL, contacted_at TEXT, comment TEXT, assignee TEXT,
          next_contact_at TEXT, created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_contact_interactions_org
          ON contact_interactions(organization_id, id DESC);
        CREATE INDEX IF NOT EXISTS idx_contact_state_status
          ON organization_contact_state(status, next_contact_at);
        """)
        organization_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(organizations)")
        }
        for column, definition in MIGRATION_COLUMNS.items():
            if column not in organization_columns:
                self.connection.execute(
                    f"ALTER TABLE organizations ADD COLUMN {column} {definition}"
                )
        job_columns = {
            row["name"] for row in self.connection.execute("PRAGMA table_info(collection_jobs)")
        }
        if "country" not in job_columns:
            self.connection.execute("ALTER TABLE collection_jobs ADD COLUMN country TEXT")
        if "mode" not in job_columns:
            self.connection.execute("ALTER TABLE collection_jobs ADD COLUMN mode TEXT")
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_organizations_leads "
            "ON organizations(location_match, website_status, lead_priority)"
        )
        self.connection.execute(
            "UPDATE organizations SET requested_city=city "
            "WHERE requested_city IS NULL AND city IS NOT NULL"
        )
        # Мягкая миграция: старые сборы могли сохранить ссылки на каталоги
        # и соцсети. Приводим их к тем же правилам, что и новые записи.
        rows = self.connection.execute(
            "SELECT id, website, source FROM organizations WHERE website IS NOT NULL AND website != ''"
        ).fetchall()
        for row in rows:
            website = _stored_website(row["website"], row["source"])
            if website != row["website"]:
                self.connection.execute(
                    "UPDATE organizations SET website=?, website_status=?, updated_at=? WHERE id=?",
                    (website, "WEBSITE_FOUND" if website else "NO_WEBSITE", now(), row["id"]),
                )
        self.connection.execute(
            "UPDATE organizations SET website_status='WEBSITE_FOUND' "
            "WHERE website_status IS NULL AND website IS NOT NULL AND website != ''"
        )
        self.connection.execute(
            "UPDATE organizations SET website_status='NO_WEBSITE' "
            "WHERE website_status IS NULL AND (website IS NULL OR website = '')"
        )
        # Older Lead Hunter runs could report "completed" after only the first
        # clipped 2GIS page. Preserve their checkpoints, but expose the honest
        # partial state so the next run can resume them.
        self.connection.execute(
            "UPDATE collection_jobs SET status='partial' "
            "WHERE mode='lead_hunter' AND status='completed' "
            "AND processed_count < limit_count"
        )
        self.connection.commit()

    def start_job(self, source, city, query, limit, fresh=False, country=None, mode="collect"):
        timestamp = now()
        self.connection.execute("""INSERT INTO collection_jobs
          (source, city, query, limit_count, status, created_at, updated_at, country, mode)
          VALUES (?, ?, ?, ?, 'running', ?, ?, ?, ?)
          ON CONFLICT(source, city, query) DO UPDATE SET
          limit_count=excluded.limit_count, status='running', last_error=NULL,
          country=excluded.country, mode=excluded.mode, updated_at=excluded.updated_at""",
          (source, city, query, limit, timestamp, timestamp, country, mode))
        self.connection.commit()
        if fresh:
            self.connection.execute(
                "DELETE FROM collection_items WHERE job_id = "
                "(SELECT id FROM collection_jobs WHERE source=? AND city=? AND query=?)",
                (source, city, query),
            )
            self.connection.execute(
                """UPDATE collection_jobs
                   SET processed_count=0, found_count=0, updated_at=?
                   WHERE source=? AND city=? AND query=?""",
                (now(), source, city, query),
            )
            self.connection.commit()
        return self.connection.execute(
            "SELECT * FROM collection_jobs WHERE source=? AND city=? AND query=?", (source, city, query)
        ).fetchone()

    def item_done(self, job_id, item_key):
        return self.connection.execute(
            "SELECT 1 FROM collection_items WHERE job_id=? AND item_key=? AND status='done'", (job_id, item_key)
        ).fetchone() is not None

    def completed_item_keys(self, job_id):
        rows = self.connection.execute(
            "SELECT item_key FROM collection_items WHERE job_id=? AND status='done'", (job_id,)
        ).fetchall()
        return {row["item_key"] for row in rows}

    def incomplete_location_item_keys(self, job_id):
        """Return checkpoints whose saved card still lacks address evidence.

        They remain valid resume checkpoints, but Lead Hunter must revisit the
        2GIS detail page after selector changes so city validation and website
        scoring are not permanently skipped.
        """
        rows = self.connection.execute(
            """SELECT item.item_key
               FROM collection_items AS item
               JOIN organizations AS organization
                 ON organization.record_key = item.item_key
               WHERE item.job_id = ? AND item.status = 'done'
                 AND (organization.address IS NULL OR TRIM(organization.address) = '')""",
            (job_id,),
        ).fetchall()
        return {row["item_key"] for row in rows}

    def _save_organization(self, organization: Organization) -> tuple[int, bool]:
        organization.website = _stored_website(organization.website, organization.source)
        if organization.requested_city is None:
            organization.requested_city = organization.city
        if organization.website_status is None:
            organization.website_status = (
                "WEBSITE_FOUND" if organization.website else "NO_WEBSITE"
            )
        key = record_key(organization.source, organization.source_id, organization.source_url,
                         organization.name, organization.phone, organization.address)
        existing = self.connection.execute(
            "SELECT * FROM organizations WHERE record_key=?", (key,)
        ).fetchone()
        existed = existing is not None
        if existing is not None:
            same_website = (existing["website"] or "") == (organization.website or "")
            if same_website:
                analysis_refresh = bool(
                    organization.website_analyzed_at
                    and organization.website_analyzed_at != existing["website_analyzed_at"]
                )
                if not analysis_refresh:
                    for field_name in ANALYSIS_FIELDS:
                        if getattr(organization, field_name) is None:
                            setattr(organization, field_name, self._decode_value(field_name, existing[field_name]))
                    if (
                        organization.website_status in {"WEBSITE_FOUND", "NO_WEBSITE"}
                        and existing["website_status"]
                        in {"WEBSITE_VERIFIED", "WEBSITE_UNCERTAIN", "WEBSITE_BLOCKED"}
                    ):
                        organization.website_status = existing["website_status"]
            elif not organization.website_analyzed_at:
                for field_name in ANALYSIS_FIELDS:
                    setattr(organization, field_name, None)
                organization.website_status = (
                    "WEBSITE_FOUND" if organization.website else "NO_WEBSITE"
                )
        timestamp = now()
        organization.phone = normalize_phone(organization.phone)
        values = [key]
        for field_name in ORGANIZATION_FIELDS:
            values.append(self._encode_value(field_name, getattr(organization, field_name)))
        values.extend((timestamp, timestamp))
        columns = ("record_key",) + ORGANIZATION_FIELDS + ("collected_at", "updated_at")
        update_fields = [name for name in ORGANIZATION_FIELDS if name != "source"]
        update_sql = ", ".join(f"{name}=excluded.{name}" for name in update_fields)
        placeholders = ", ".join("?" for _ in columns)
        self.connection.execute(
            f"INSERT INTO organizations ({', '.join(columns)}) VALUES ({placeholders}) "
            f"ON CONFLICT(record_key) DO UPDATE SET {update_sql}, updated_at=excluded.updated_at",
            values,
        )
        row = self.connection.execute("SELECT id FROM organizations WHERE record_key=?", (key,)).fetchone()
        return row["id"], not existed

    @staticmethod
    def _encode_value(field_name, value):
        if field_name in JSON_FIELDS:
            return json.dumps(value, ensure_ascii=False) if value is not None else None
        if field_name in BOOL_FIELDS and value is not None:
            return int(bool(value))
        return value

    @staticmethod
    def _decode_value(field_name, value):
        if field_name in JSON_FIELDS:
            if value in (None, ""):
                return None
            try:
                return json.loads(value)
            except (TypeError, json.JSONDecodeError):
                return []
        if field_name in BOOL_FIELDS and value is not None:
            return bool(value)
        return value

    def row_to_organization(self, row) -> Organization:
        return Organization(**{
            field_name: self._decode_value(field_name, row[field_name])
            for field_name in ORGANIZATION_FIELDS
            if field_name in row.keys()
        })

    def website_analysis_is_fresh(self, row, recheck_after_hours=168) -> bool:
        from app.website.usability import ASSESSMENT_VERSION
        # Failed discovery is not a reusable website-analysis result: a later
        # bounded retry should be allowed even inside the success cache window.
        if row["website_status"] == "SEARCH_FAILED":
            return False
        if row["assessment_version"] != ASSESSMENT_VERSION:
            return False
        analyzed_at = row["website_analyzed_at"]
        if not analyzed_at:
            return False
        try:
            analyzed = datetime.fromisoformat(analyzed_at)
            if analyzed.tzinfo is None:
                analyzed = analyzed.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return False
        return datetime.now(timezone.utc) - analyzed < timedelta(hours=recheck_after_hours)

    def start_collection_attempt(self, job_id, method="playwright"):
        cursor = self.connection.execute(
            "INSERT INTO collection_attempts(job_id,method,started_at) VALUES(?,?,?)",
            (job_id, method, now()),
        )
        self.connection.commit()
        return cursor.lastrowid

    def finish_collection_attempt(self, attempt_id, *, outcome, network_requested=False,
                                  http_status=None, final_url=None, captcha_detected=False,
                                  error_summary=None, new_count=0, existing_seen_count=0,
                                  changed_count=0, checkpoint_skipped_count=0, duplicate_count=0):
        self.connection.execute(
            """UPDATE collection_attempts SET finished_at=?,network_requested=?,http_status=?,
               final_url=?,captcha_detected=?,outcome=?,error_summary=?,new_count=?,
               existing_seen_count=?,changed_count=?,checkpoint_skipped_count=?,duplicate_count=?
               WHERE id=?""",
            (now(), int(bool(network_requested)), http_status, safe_url(final_url),
             int(bool(captcha_detected)), outcome, error_summary, new_count, existing_seen_count,
             changed_count, checkpoint_skipped_count, duplicate_count, attempt_id),
        )
        self.connection.commit()

    def latest_collection_attempt(self):
        return self.connection.execute(
            "SELECT * FROM collection_attempts ORDER BY id DESC LIMIT 1"
        ).fetchone()

    def collection_attempts(self, job_id):
        return self.connection.execute(
            "SELECT * FROM collection_attempts WHERE job_id=? ORDER BY id DESC", (job_id,)
        ).fetchall()

    def save_organization(self, organization: Organization) -> tuple[int, bool]:
        result = self._save_organization(organization)
        self.connection.commit()
        return result

    def _mark_item(self, job_id, item_key, status="done", error=None):
        self.connection.execute("""INSERT INTO collection_items(job_id,item_key,status,error,processed_at)
          VALUES (?, ?, ?, ?, ?) ON CONFLICT(job_id,item_key) DO UPDATE SET
          status=excluded.status,error=excluded.error,processed_at=excluded.processed_at""",
          (job_id, item_key, status, error, now()))
        self.connection.execute("""UPDATE collection_jobs SET processed_count =
          (SELECT COUNT(*) FROM collection_items WHERE job_id=? AND status='done'), updated_at=? WHERE id=?""",
          (job_id, now(), job_id))

    def mark_item(self, job_id, item_key, status="done", error=None):
        self._mark_item(job_id, item_key, status, error)
        self.connection.commit()

    def save_organization_and_item(self, job_id, organization, item_key):
        """Save an organization and its resume checkpoint atomically."""
        try:
            organization_id, inserted = self._save_organization(organization)
            self._mark_item(job_id, item_key)
            self.connection.commit()
            return organization_id, inserted
        except Exception:
            self.connection.rollback()
            raise

    def save_organization_and_item_with_change(self, job_id, organization, item_key):
        """Save an organization/checkpoint and distinguish insert from a real data change."""
        try:
            key = record_key(organization.source, organization.source_id, organization.source_url,
                             organization.name, organization.phone, organization.address)
            old = self.connection.execute(
                "SELECT * FROM organizations WHERE record_key=?", (key,)
            ).fetchone()
            before = tuple(old[field] for field in BUSINESS_FIELDS) if old else None
            organization_id, inserted = self._save_organization(organization)
            current = self.connection.execute(
                "SELECT * FROM organizations WHERE id=?", (organization_id,)
            ).fetchone()
            after = tuple(current[field] for field in BUSINESS_FIELDS)
            changed = bool(old is not None and before != after)
            self._mark_item(job_id, item_key)
            self.connection.commit()
            return organization_id, inserted, changed
        except Exception:
            self.connection.rollback()
            raise

    def update_job_stats(self, job_id, found_count=None):
        if found_count is None:
            self.connection.execute(
                """UPDATE collection_jobs
                   SET processed_count=(
                       SELECT COUNT(*) FROM collection_items
                       WHERE job_id=? AND status='done'
                   ), updated_at=?
                   WHERE id=?""",
                (job_id, now(), job_id),
            )
        else:
            self.connection.execute(
                """UPDATE collection_jobs
                   SET found_count=?, processed_count=(
                       SELECT COUNT(*) FROM collection_items
                       WHERE job_id=? AND status='done'
                   ), updated_at=?
                   WHERE id=?""",
                (found_count, job_id, now(), job_id),
            )
        self.connection.commit()

    def finish_job(self, job_id, status="completed", error=None):
        self.connection.execute("UPDATE collection_jobs SET status=?, last_error=?, updated_at=? WHERE id=?",
                                (status, error, now(), job_id))
        self.connection.commit()

    def organizations(self):
        return self.connection.execute("SELECT * FROM organizations ORDER BY id").fetchall()

    def organization(self, organization_id):
        return self.connection.execute(
            "SELECT * FROM organizations WHERE id=?", (organization_id,)
        ).fetchone()

    def contact_state(self, organization_id):
        row = self.connection.execute(
            "SELECT * FROM organization_contact_state WHERE organization_id=?",
            (organization_id,),
        ).fetchone()
        if row:
            return dict(row)
        return {
            "organization_id": organization_id,
            "status": CONTACT_STATUSES[0],
            "last_call_at": None,
            "comment": None,
            "assignee": None,
            "next_contact_at": None,
            "updated_at": None,
        }

    def contact_history(self, organization_id, limit=100):
        return self.connection.execute(
            "SELECT * FROM contact_interactions WHERE organization_id=? ORDER BY id DESC LIMIT ?",
            (organization_id, max(1, min(int(limit), 500))),
        ).fetchall()

    def save_contact_interaction(self, organization_id, *, status, contacted_at=None,
                                 comment=None, assignee=None, next_contact_at=None):
        if status not in CONTACT_STATUSES:
            raise ValueError("Неизвестный статус обращения")
        if not self.organization(organization_id):
            raise ValueError("Организация не найдена")
        timestamp = now()
        self.connection.execute(
            """INSERT INTO contact_interactions
               (organization_id,status,contacted_at,comment,assignee,next_contact_at,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (organization_id, status, contacted_at, comment, assignee, next_contact_at, timestamp),
        )
        self.connection.execute(
            """INSERT INTO organization_contact_state
               (organization_id,status,last_call_at,comment,assignee,next_contact_at,updated_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(organization_id) DO UPDATE SET
                 status=excluded.status,
                 last_call_at=COALESCE(excluded.last_call_at,organization_contact_state.last_call_at),
                 comment=excluded.comment, assignee=excluded.assignee,
                 next_contact_at=excluded.next_contact_at, updated_at=excluded.updated_at""",
            (organization_id, status, contacted_at, comment, assignee, next_contact_at, timestamp),
        )
        self.connection.commit()
        return self.contact_state(organization_id)

    def recent_organizations(self, limit=50, search="", filters=None):
        limit = max(1, min(int(limit), 500))
        filters = filters or {}
        conditions = []
        parameters = []
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append(
                "(name LIKE ? OR city LIKE ? OR detected_city LIKE ? OR category LIKE ? "
                "OR address LIKE ? OR phone LIKE ? OR website LIKE ?)"
            )
            parameters.extend([pattern] * 7)
        if filters.get("lead_hunter"):
            conditions.extend(("location_match = 1", "website_status = 'WEBSITE_VERIFIED'"))
        if filters.get("own_website"):
            conditions.append("website IS NOT NULL AND website != ''")
        numeric_filters = {
            "website_min": ("website_score >= ?", int),
            "website_max": ("website_score <= ?", int),
            "lead_min": ("lead_score >= ?", int),
            "lead_max": ("lead_score <= ?", int),
        }
        for key, (condition, converter) in numeric_filters.items():
            value = filters.get(key)
            if value not in (None, ""):
                conditions.append(condition)
                parameters.append(converter(value))
        if filters.get("one_page"):
            conditions.append("is_one_page = 1")
        if filters.get("outdated"):
            conditions.append("redesign_status = 'RECOMMENDED'")
        if filters.get("redesign"):
            conditions.append("redesign_status IN ('RECOMMENDED', 'REVIEW')")
        if filters.get("no_mobile"):
            conditions.append("mobile_friendly = 0")
        if filters.get("no_https"):
            conditions.append("https_enabled = 0")
        if filters.get("contact_status"):
            conditions.append("COALESCE(contact_state.status, ?) = ?")
            parameters.extend((CONTACT_STATUSES[0], filters["contact_status"]))
        if filters.get("exclude_refused"):
            conditions.append("COALESCE(contact_state.status, ?) != ?")
            parameters.extend((CONTACT_STATUSES[0], "Отказался"))
        if filters.get("needs_callback"):
            conditions.append(
                "contact_state.status = 'Перезвонить позже' AND contact_state.next_contact_at IS NOT NULL "
                "AND datetime(contact_state.next_contact_at) <= datetime('now','localtime')"
            )
        priority = str(filters.get("priority") or "").upper()
        if priority in {"HIGH", "MEDIUM", "LOW"}:
            conditions.append("lead_priority = ?")
            parameters.append(priority)
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        parameters.append(limit)
        return self.connection.execute(
            f"""SELECT organizations.*,
                      COALESCE(contact_state.status, ?) AS contact_status,
                      contact_state.last_call_at, contact_state.comment AS contact_comment,
                      contact_state.assignee AS contact_assignee,
                      contact_state.next_contact_at
               FROM organizations LEFT JOIN organization_contact_state AS contact_state
                 ON contact_state.organization_id=organizations.id{where}
               ORDER BY lead_score DESC, organizations.id DESC LIMIT ?""",
            [CONTACT_STATUSES[0], *parameters]
        ).fetchall()

    def jobs(self, limit=100):
        return self.connection.execute(
            "SELECT * FROM collection_jobs ORDER BY updated_at DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()

    def job_organizations(self, job_id):
        return self.connection.execute(
            """SELECT o.*
               FROM collection_items AS item
               JOIN organizations AS o ON o.record_key = item.item_key
               WHERE item.job_id = ? AND item.status = 'done'
               ORDER BY item.processed_at DESC, o.id DESC""",
            (job_id,),
        ).fetchall()

    def dashboard_stats(self):
        organizations = self.connection.execute(
            """SELECT COUNT(*) AS total,
                      SUM(phone IS NOT NULL AND phone != '') AS with_phone,
                      SUM(website IS NOT NULL AND website != '') AS with_website,
                      SUM(address IS NOT NULL AND address != '') AS with_address,
                      SUM(website_status = 'WEBSITE_VERIFIED') AS with_own_website,
                      SUM(website_analyzed_at IS NOT NULL) AS sites_checked,
                      SUM(redesign_status = 'RECOMMENDED') AS outdated_sites,
                      SUM(is_one_page = 1) AS one_page_sites,
                      SUM(website_status = 'WEBSITE_VERIFIED' AND mobile_friendly = 0) AS without_mobile,
                      SUM(lead_priority = 'HIGH') AS high_priority,
                      SUM(lead_priority = 'MEDIUM') AS medium_priority,
                      SUM(lead_priority = 'LOW') AS low_priority
               FROM organizations"""
        ).fetchone()
        jobs = self.connection.execute(
            """SELECT COUNT(*) AS total,
                      SUM(status = 'completed') AS completed,
                      SUM(status = 'running') AS running,
                      SUM(status = 'blocked') AS blocked,
                      SUM(status = 'failed') AS failed,
                      SUM(status = 'partial') AS partial
               FROM collection_jobs"""
        ).fetchone()
        return {
            "organizations": dict(organizations),
            "jobs": dict(jobs),
        }

    def job(self, job_id):
        return self.connection.execute("SELECT * FROM collection_jobs WHERE id=?", (job_id,)).fetchone()
