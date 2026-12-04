import re
from collections.abc import Iterable


RUSSIA_ALIASES = {"россия", "рф", "российская федерация"}
DEFAULT_KRASNODAR_ALIASES = (
    "Краснодар",
    "г. Краснодар",
    "город Краснодар",
    "Краснодар, Краснодарский край",
    "Краснодар городской округ",
)


def normalize_location_name(value: str | None) -> str:
    if not value:
        return ""
    value = value.casefold().replace("ё", "е")
    value = re.sub(r"\bг\s*\.", "город ", value)
    value = re.sub(r"[^0-9a-zа-я]+", " ", value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()


def configured_aliases(locations: dict | None, country: str, city: str) -> list[str]:
    if not locations:
        return list(DEFAULT_KRASNODAR_ALIASES) if normalize_location_name(city) == "краснодар" else [city]
    country_config = next(
        (value for key, value in locations.items()
         if normalize_location_name(key) == normalize_location_name(country)),
        {},
    )
    city_config = next(
        (value for key, value in (country_config or {}).items()
         if normalize_location_name(key) == normalize_location_name(city)),
        {},
    )
    aliases = list((city_config or {}).get("aliases") or [])
    return aliases or [city]


def _contains_alias(value: str, aliases: Iterable[str]) -> bool:
    normalized = normalize_location_name(value)
    if not normalized:
        return False
    for alias in aliases:
        candidate = normalize_location_name(alias)
        if candidate and re.search(rf"(?<!\w){re.escape(candidate)}(?!\w)", normalized):
            return True
    return False


def detect_city_from_address(
    detected_address: str | None,
    requested_city: str | None = None,
    aliases: Iterable[str] | None = None,
) -> str | None:
    """Extract a conservative locality from an address.

    The requested city is returned only when its configured alias is explicit.
    Otherwise an explicit city/settlement marker or the first address segment is
    returned, allowing the validator to reject nearby settlements.
    """
    if not detected_address:
        return None
    aliases = list(aliases or ([requested_city] if requested_city else []))
    if requested_city and _contains_alias(detected_address, aliases):
        return requested_city
    normalized = normalize_location_name(detected_address)
    marker = re.search(
        r"\b(?:город|станица|ст|село|поселок|пгт|аул)\s+([а-яa-z-]+(?:\s+[а-яa-z-]+)?)",
        normalized,
        re.IGNORECASE,
    )
    if marker:
        return marker.group(1).title()
    first = re.split(r"[,;]", detected_address, maxsplit=1)[0].strip()
    first_normalized = normalize_location_name(first)
    non_locality = ("улица", "ул ", "проспект", "шоссе", "переулок", "микрорайон")
    if first and not any(first_normalized.startswith(prefix) for prefix in non_locality):
        return first
    return None


def is_business_in_requested_city(
    requested_country,
    requested_city,
    detected_address,
    detected_city=None,
    aliases: Iterable[str] | None = None,
) -> bool:
    """Return true only when the business location is positively confirmed."""
    if normalize_location_name(requested_country) not in RUSSIA_ALIASES:
        return False
    if not requested_city:
        return False
    if aliases is None:
        aliases = (
            DEFAULT_KRASNODAR_ALIASES
            if normalize_location_name(requested_city) == "краснодар"
            else (requested_city,)
        )
    aliases = tuple(aliases)
    if detected_city:
        # Explicit locality wins over an ambiguous regional/address mention.
        return _contains_alias(detected_city, aliases)
    return _contains_alias(detected_address or "", aliases)
