from dataclasses import dataclass
from typing import Any


@dataclass
class Organization:
    source: str
    source_id: str | None = None
    source_url: str | None = None
    name: str | None = None
    city: str | None = None
    region: str | None = None
    category: str | None = None
    address: str | None = None
    phone: str | None = None
    website: str | None = None
    rating: float | None = None
    reviews_count: int | None = None
    search_query: str | None = None
    requested_country: str | None = None
    requested_city: str | None = None
    detected_city: str | None = None
    location_match: bool | None = None
    website_status: str | None = None
    website_confidence: float | None = None
    website_verification_reasons: list[str] | None = None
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
    old_technologies: list[str] | None = None
    modern_html: bool | None = None
    website_problems: list[str] | None = None
    lead_score: int | None = None
    lead_priority: str | None = None
    lead_reasons: list[str] | None = None
    website_analyzed_at: str | None = None
    website_analysis_error: str | None = None
    usability_metrics: dict | None = None
    website_screenshots: dict | None = None
    assessment_version: int | None = None
    redesign_status: str | None = None
    website_source: str | None = None
    website_search_notes: list[str] | None = None

    def apply(self, values: Any) -> "Organization":
        """Apply fields from a dataclass, mapping, or analysis result."""
        source = values if isinstance(values, dict) else vars(values)
        for key, value in source.items():
            if hasattr(self, key):
                setattr(self, key, value)
        return self
