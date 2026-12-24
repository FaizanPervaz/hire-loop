"""What a fixed field may hold: a real e-mail, web address, year, phone number or country."""

import re
from urllib.parse import urlsplit

from hireloop.countries import CODES, NAMES, country

_LINKS = ("facts.linkedin", "facts.github", "facts.website")


def _phone(value: str) -> bool:
    """A number as people write one: digits with spaces, dots, dashes, brackets or slashes, "+" only in front."""
    text = value.strip()
    if not re.fullmatch(r"\(?\+?[\d\s().\-/\u2010-\u2015]+", text) or "+" in text.lstrip("(")[1:]:
        return False
    return 7 <= len(re.sub(r"\D", "", text)) <= 15


def fixed(path: str, value):
    """The value as it may be stored, or None when it is not one. Fields with no rule come back unchanged."""
    if path == "facts.country_of_residence":
        return country(value)
    if path == "facts.citizenship":
        found = [country(v) for v in value]
        return found if all(found) else None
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
