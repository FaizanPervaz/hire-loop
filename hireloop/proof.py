"""What the person's own details prove about a question the AI has split up (systemdesign §4). No AI here.

A skill is proven word for word by a line of the CV or the skills list. Where the person lives proves a Yes or a No
about being in named places. Anything else is None: the person, or a later step, decides; never a No from a gap.
"""

import re

from hireloop import limits
from hireloop.countries import country as country_of
from hireloop.text import decode

_SECOND = re.compile(r"(?i)\b(?:relocat\w*|commut\w*|willing|able|open to)\b")


def _words(part: str, text: str, *, exact: bool = False) -> bool:
    """``part`` as whole words in ``text``, a plural s aside."""
    stem = part[:-1] if not exact and part.lower().endswith("s") else part
    return bool(re.search(rf"(?<!\w){re.escape(stem)}{'' if exact else 's?'}(?![\w+#])", text,
                          0 if exact else re.I))


def has_skill(detail: dict, label: str, skills, lines: list[dict]) -> list | None:
    """The CV lines (their numbers, or "skills" for the list) that prove a Yes, else None."""
    parts, need, degree = detail.get("parts"), detail.get("need"), detail.get("degree")
    label = decode(label)
    if not parts or not isinstance(parts, list) or need not in ("any", "all") or degree not in ("none", "strong") \
            or detail.get("more") or limits._FIGURE.search(label) or limits._ANY_NUMBER.search(label) \
            or limits._WHEN.search(label):
        return None
    listed = [s["name"] for s in skills]
    kinds = ("job", "project") if degree == "strong" else ("job", "project", "skills")
    shown = []
    for part in parts:
        if not isinstance(part, str) or not part.strip() or not _words(part, label):
            return None  # not words of the question
        short = len(part) <= 3  # Go, R, C: ordinary letters in running text
        if short and part not in listed:
            continue
        found = next((line["n"] for line in lines if line["kind"] in kinds and not line["not_done"]
                      and _words(part, line["text"], exact=short)), None)
        if found is None and degree == "none" and any(part.casefold() == name.casefold() for name in listed):
            found = "skills"
        if found is not None:
            shown.append(found)
    if not shown or (need == "all" and len(shown) < len(parts)):
        return None
    return list(dict.fromkeys(shown))


def located(detail: dict, label: str, facts: dict) -> str | None:
    """"yes", "no" or None for "are you located in one of these places"."""
    places, label = detail.get("places"), decode(label)
    if not places or not isinstance(places, list) or detail.get("more") or _SECOND.search(label):
        return None
    if not all(isinstance(p, dict) and isinstance(p.get("name"), str) and _words(p["name"], label) for p in places):
        return None
    city, home = str(facts.get("city") or "").strip().casefold(), facts.get("country_of_residence")
    for place in places:
        if city and place["name"].casefold() == city and place.get("country") in (home, None) and home:
            return "yes"
        if home and country_of(place["name"]) == home:
            return "yes"
    countries = [country_of(p["name"]) or p.get("country") for p in places]
    if home and all(countries) and home not in countries:
        return "no"
    return None
