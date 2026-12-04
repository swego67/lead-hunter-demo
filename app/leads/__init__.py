"""Lead Hunter validation and scoring primitives."""

from app.leads.scorer import LeadScoreResult, calculate_lead_score
from app.leads.website_verifier import WebsiteStatus, WebsiteVerification

__all__ = [
    "LeadScoreResult",
    "WebsiteStatus",
    "WebsiteVerification",
    "calculate_lead_score",
]
