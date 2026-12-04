from abc import ABC, abstractmethod
from collections.abc import Iterator
from app.db.models import Organization


class CollectorBlocked(RuntimeError):
    """Raised when a source presents an explicit block or CAPTCHA."""

    def __init__(self, message: str, reason: str = "blocked"):
        super().__init__(message)
        self.reason = reason


class CollectorNoResults(RuntimeError):
    """Raised when the source explicitly reports an empty result set."""


class CollectorUnrecognizedResults(RuntimeError):
    """Raised when a result page cannot be classified or parsed safely."""


class CollectorTransientError(RuntimeError):
    """Raised when a temporary upstream/network error persists after bounded retries."""


class CollectorNotImplemented(RuntimeError):
    """Raised when a source is known but its collector is not implemented yet."""


class BaseCollector(ABC):
    source: str

    @abstractmethod
    def collect(self, city: str, query: str, limit: int) -> Iterator[Organization]:
        raise NotImplementedError
