"""The applicant's own details, so that none of them goes to the AI with a question.

``find`` compares without case and spacing, on word edges, and returns field
names only: a value is never returned, logged or put in an error.
"""

import re

_NAMES = ("first_name", "last_name", "full_name", "preferred_name")
_TEXTS = ("email", "street", "linkedin", "github", "website", "other_links")


def _spread(value: str) -> str:
    """The value with any spacing, or none, between its characters."""
    return r"\s*".join(re.escape(c) for c in value if not c.isspace())


def values(profile) -> list[tuple[str, str]]:
    """``(field name, pattern)`` for every detail worth looking for."""
    found = []
    facts = profile.facts
    for name in _NAMES:
        found += [(name, part) for part in str(facts.get(name, "")).split() if len(part) >= 3]
    for name in _TEXTS:
        raw = facts.get(name, "")
        for value in raw if isinstance(raw, list) else str(raw).split(", ") if name == "other_links" else [raw]:
            if len(str(value)) >= 5:
                found.append((name, str(value).rstrip("/")))
    patterns = [(name, rf"(?<!\w){_spread(value)}(?!\w)") for name, value in found]
    digits = re.sub(r"\D", "", str(facts.get("phone", "")))
    if len(digits) >= 7:
        patterns.append(("phone", r"[\s().+-]*".join(digits[-7:])))
    for typed in profile.answer_book.values():
        if len(str(typed).strip()) >= 8:
            patterns.append(("saved answer", _spread(str(typed).strip())))
    return patterns


def find(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    """The names of the fields whose value stands in the text."""
    return sorted({name for name, pattern in patterns if re.search(pattern, text, re.I)})
