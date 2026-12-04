"""Server-side opt-in for personal Places preview. Never serialize credentials."""
from dataclasses import dataclass, field

from .google_places import HttpTransport, PlacesError


@dataclass(frozen=True)
class GoogleAccess:
    enabled: bool = False
    terms_reviewed: bool = False
    key: str = field(default="", repr=False)
    daily_limit: int = 30
    monthly_limit: int = 900

    def __post_init__(self):
        for value, maximum in ((self.daily_limit, 100), (self.monthly_limit, 1000)):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
                raise ValueError("Лимиты Google: 1–100 запросов/день, 1–1000 запросов/месяц")

    def check(self):
        if not self.enabled:
            raise PlacesError("not_enabled")
        if not self.terms_reviewed:
            raise PlacesError("terms_required")
        if not isinstance(self.key, str) or not self.key or len(self.key) > 500 or not self.key.isascii() or any(c.isspace() for c in self.key):
            raise PlacesError("missing_key")

    def transport(self):
        self.check()
        return HttpTransport(self.key, authorized=True)

    def public_status(self):
        try:
            self.check()
            reason = "ready"
        except PlacesError as exc:
            reason = exc.code
        return {"live_enabled": reason == "ready", "readiness": reason,
                "daily_limit": self.daily_limit, "monthly_limit": self.monthly_limit,
                "scope": "personal_preview", "billing_verified": False}
