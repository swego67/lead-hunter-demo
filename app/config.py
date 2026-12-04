from dataclasses import dataclass, field
from pathlib import Path
import os


def _default_locations():
    return {
        "Россия": {
            "Краснодар": {
                "aliases": [
                    "Краснодар",
                    "г. Краснодар",
                    "город Краснодар",
                    "Краснодар, Краснодарский край",
                    "Краснодар городской округ",
                ]
            }
        }
    }


def _default_website_settings():
    return {
        "max_pages": 5,
        "search_enabled": True,
        "search_max_candidates": 4,
        "timeout_ms": 15000,
        "recheck_after_hours": 168,
        "concurrency": 3,
        "performance_good_seconds": 3.0,
        "desktop_viewport": {"width": 1920, "height": 1080},
        "mobile_viewport": {"width": 390, "height": 844},
    }


def _default_website_scoring():
    from app.website.scoring import DEFAULT_WEIGHTS
    return dict(DEFAULT_WEIGHTS)


def _default_lead_scoring():
    from app.leads.scorer import DEFAULT_WEIGHTS
    return {'high': 70, 'medium': 30, 'weights': dict(DEFAULT_WEIGHTS)}


@dataclass
class Settings:
    database_path: Path = Path("data/organizations.sqlite3")
    log_path: Path = Path("logs/app.log")
    request_delay: float = 1.5
    timeout_ms: int = 30000
    headless: bool = True
    collector_headless: bool | None = None
    browser_executable_path: str | None = None
    debug_dir: Path = Path("data/debug")
    city_slugs: dict = field(default_factory=dict)
    selectors: dict = field(default_factory=dict)
    country: str = "Россия"
    default_location: dict = field(default_factory=lambda: {"city": "Краснодар"})
    locations: dict = field(default_factory=_default_locations)
    website: dict = field(default_factory=_default_website_settings)
    website_scoring: dict = field(default_factory=_default_website_scoring)
    lead_scoring: dict = field(default_factory=_default_lead_scoring)

    @classmethod
    def from_file(cls, path: str | Path = "config.yaml") -> "Settings":
        values = {}
        config_path = Path(path)
        if config_path.exists():
            import yaml
            values = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        values["database_path"] = Path(os.getenv("DATABASE_PATH", values.get("database_path", "data/organizations.sqlite3")))
        values["log_path"] = Path(os.getenv("LOG_PATH", values.get("log_path", "logs/app.log")))
        values["debug_dir"] = Path(values.get("debug_dir", "data/debug"))
        settings = cls(**{key: value for key, value in values.items() if key in cls.__dataclass_fields__})
        # Nested sections are merged so a short user config does not silently
        # remove safe defaults introduced by newer releases.
        settings.website = {**_default_website_settings(), **(settings.website or {})}
        settings.website_scoring = {
            **_default_website_scoring(), **(settings.website_scoring or {})
        }
        configured_lead = settings.lead_scoring or {}
        settings.lead_scoring = {
            **_default_lead_scoring(),
            **configured_lead,
            "weights": {
                **_default_lead_scoring()["weights"],
                **(configured_lead.get("weights") or {}),
            },
        }
        return settings

    def prepare_directories(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.debug_dir.mkdir(parents=True, exist_ok=True)
