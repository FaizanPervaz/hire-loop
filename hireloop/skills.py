"""Skill questions ("experience with X", "years of X") answered from the profile's list.

The whole question must match, and X must be a listed name or alias exactly. An
unlisted skill has no answer: it is never a No. Punctuation is kept, so C, C++
and C# stay different.
"""

import re

from hireloop.text import decode

_EXPERIENCE = (
    r"(?:do you have|have you had|have you got) (?:any )?(?:(?:prior|previous|professional|hands[- ]on|work) )*"
    r"experience (?:working )?(?:with|in|using) (?P<x>.+)",
)
_WORDS = r"(?:(?:professional|relevant|work|hands[- ]on) )*"
_YEARS = (
    rf"how many years (?:of )?{_WORDS}experience do you have (?:working )?(?:with|in|using) (?P<x>.+)",
    rf"how many years of {_WORDS}(?P<x>.+?) experience do you have",
    rf"years of {_WORDS}experience (?:with|in|using) (?P<x>.+)",
)


# X with one of these is more than one skill, or more than one question.
_SECOND_ASK = re.compile(r"[?;:,]|\. |\b(?:if|and|or)\b")


def _plain(text: str) -> str:
    """Lower case, single spaces, without the trailing question and required marks."""
    text = re.sub(r"\((?:required|optional)\)", " ", decode(text).lower())
    return " ".join(text.split()).rstrip(" ?*:.✱")


def question(label: str) -> tuple[str, str] | None:
    """``(meaning, X)`` when the whole label asks about one skill, else None."""
    text = _plain(label)
    for meaning, patterns in (("skill_experience", _EXPERIENCE), ("skill_years", _YEARS)):
        for pattern in patterns:
            if (match := re.fullmatch(pattern, text)) and not _SECOND_ASK.search(match["x"]):
                return meaning, match["x"]
    return None


def find(skills: list[dict], subject: str) -> dict | None:
    """The listed skill whose name or alias is exactly ``subject``."""
    wanted = _plain(subject)
    return next(
        (s for s in skills if wanted in (_plain(n) for n in (s["name"], *s.get("aliases", [])))), None
    )


_RANGE = (
    (r"(\d+)\s*(?:-|–|to)\s*(\d+)(?: years?)?", lambda years, low, high: low <= years <= high),
    (r"(\d+)\s*\+(?: years?)?", lambda years, low: years >= low),
    (r"less than (\d+)(?: years?)?", lambda years, high: years < high),
    (r"(\d+)(?: years?)?", lambda years, exact: years == exact),
)


def years_option(options: list[str], years: int) -> str | None:
    """The one offered option that contains ``years``; None when none or several do."""
    fits = []
    for option in options:
        for pattern, holds in _RANGE:
            if match := re.fullmatch(pattern, _plain(option)):
                if holds(years, *map(int, match.groups())):
                    fits.append(option)
                break
    return fits[0] if len(fits) == 1 else None
