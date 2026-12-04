import csv
from pathlib import Path


FIELDS = [
    "id", "source", "source_id", "name", "category", "city", "requested_country",
    "requested_city", "detected_city", "location_match", "region", "address", "phone",
    "website", "website_status", "website_confidence", "website_score", "lead_score",
    "lead_priority", "is_one_page", "page_count", "https_enabled", "mobile_friendly",
    "responsive", "load_time", "js_errors", "broken_links", "status_code", "final_url",
    "page_title", "has_viewport", "forms_count", "images_count", "internal_links",
    "external_links", "old_technologies", "modern_html", "website_problems", "lead_reasons",
    "website_analyzed_at", "website_analysis_error", "rating", "reviews_count", "search_query",
    "collected_at", "updated_at",
    "redesign_status", "assessment_version", "usability_metrics", "website_screenshots",
    "website_source", "website_search_notes",
]


def export_csv(rows, path: str | Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({field: row[field] for field in FIELDS} for row in rows)
