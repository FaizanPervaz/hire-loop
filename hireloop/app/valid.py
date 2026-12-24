"""What a fixed field may hold: a real e-mail, web address, year, phone number or country."""

import re
from urllib.parse import urlsplit

from hireloop import countries
from hireloop.countries import CODES, NAMES

_LINKS = ("facts.linkedin", "facts.github", "facts.website")


def _phone(value: str) -> bool:
    """A number as people write one: digits with spaces, dots, dashes, brackets or slashes, "+" only in front."""
    text = value.strip()
    if not re.fullmatch(r"\(?\+?[\d\s().\-/\u2010-\u2015]+", text) or "+" in text.lstrip("(")[1:]:
        return False
    return 7 <= len(re.sub(r"\D", "", text)) <= 15


def country(value: str) -> str | None:
    """The two letters for a country typed as its code, its name or a nationality that fits one country only."""
    found = countries.country(value)
    if found:
        return found
    meant = countries.of_nationality(value)
    return meant[0] if len(meant) == 1 else None


def citizenships(value: list) -> list[str] | None:
    """The codes of what was typed, one per line or several on one; None when a part is no one country."""
    found = []
    for line in value:
        parts = [line] if country(line) else re.split(r"[,;/&]|\band\b", line)
        for part in (p.strip() for p in parts):
            if part:
                found.append(country(part))
    return list(dict.fromkeys(found)) if found and all(found) else None


def two_countries(value) -> list[str]:
    """The countries of the first nationality typed that fits more than one."""
    for line in value if isinstance(value, list) else [value]:
        for part in [line, *re.split(r"[,;/&]|\band\b", str(line))]:
            meant = countries.of_nationality(part.strip())
            if len(meant) > 1 and not countries.country(part.strip()):
                return meant
    return []


def fixed(path: str, value):
    """The value as it may be stored, or None when it is not one. Fields with no rule come back unchanged."""
    if path == "facts.country_of_residence":
        return country(value)
    if path == "facts.citizenship":
        return citizenships(value)
    if path == "facts.email":
        return value if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]{2,}", value) else None
    if path == "facts.phone":
        return value if _phone(value) else None
    if path in _LINKS:
        parts = urlsplit(value if "//" in value else f"https://{value}")
        ok = parts.scheme in ("http", "https") and "." in (parts.hostname or "") and not re.search(r"\s", value)
        return value if ok else None
    if path.endswith("_year"):
        return value if 1950 <= int(value) <= 2040 else None
    return value
