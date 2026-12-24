"""A Yes to a question that holds a figure, a place or a condition is given only when it is proven.

Safety, not reading: it can only take a Yes back, and it never says No. Proven means that the whole question is
accounted for: every figure and place in it is covered by something the person gave, and every other word is one
that asks for nothing more. Anything left over, and the person is asked. No list of risky wordings is kept: a
wording not thought of is left over, not let through.
"""

import re

from hireloop.countries import country

_WORDS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_NUM = r"(?:\d+(?:[.,]\d+)*|" + "|".join(_WORDS) + r"|fifteen|twenty)"
_UNIT = r"(?:days?|hours?|years?|yrs?|months?|weeks?|percent|%|usd|eur|gbp|pkr|inr)"
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_MORE = r"(?:at least|a minimum of|minimum(?: of)?|min\.?)"
_CAP = r"(?:up to|a maximum of|maximum(?: of)?|max\.?|no more than|not more than|at most)"
_OTHER = r"(?:more than|less than|fewer than|over|under|within|before|no later than)"
# A number that bounds something: with a unit, a word of comparison, a currency sign or a date. "H-1B", "401(k)" are
# names.
_FIGURE = re.compile(
    rf"(?<![\w-]){_NUM}\s*(?:\+|(?:-|–|to|or)\s*{_NUM})?[\s-]*(?:full\s+)?{_UNIT}(?!\w)"
    rf"|\b(?:{_MORE}|{_CAP}|{_OTHER})\s+{_NUM}(?!\w)"
    rf"|[$€£₹]\s?\d|(?<![\w-])\d+\s*\+|\b{_NUM}\s+or\s+(?:more|older|above)\b"
    rf"|\b{_MONTH}\s+\d{{1,4}}\b|\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b", re.I)
# Any count at all, in digits or words.
_ANY_NUMBER = re.compile(r"(?<![\w-])(?:" + "|".join(_WORDS) + r"|fifteen|twenty|thirteen|fourteen|sixteen|seventeen|"
                         r"eighteen|nineteen|thirty|forty|fifty|hundred|decades?|dozen|half|quarter|once|twice|thrice)"
                         r"(?![a-z])|\d", re.I)
# The names of visas and forms. Skipped only where the question is whether sponsorship is needed.
_NAMES = re.compile(r"(?<![\w-])[A-Z]{1,2}-\d{1,3}[A-Z]?\d?(?![\w-])|\b401\s?\(?[kK]\b\)?")
_SPAN = re.compile(rf"\b(?:within|in|over|during)?\s*(?:the )?(?:next )?{_NUM}\s+(?:years?|months?|weeks?)\b", re.I)
# A day or a month named: a time today's fact may say nothing about. "may" is a month only where it dates something.
_WHEN = re.compile(r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?|january|february|march|april|june|july|august|"
                   r"september|october|november|december)\b|\b(?:in|by|from|until|since|beyond|of) may\b", re.I)
_DAYS_A_WEEK = re.compile(rf"(?:\b({_CAP}|{_MORE}|more than|less than|fewer than)\s+)?(?<![\w/-])({_NUM})"
                          rf"(?:\s*(?:-|–|to|or)\s*({_NUM}))?\s*days?\s*(?:a|per|each|/)\s*week\b", re.I)
_AT_LEAST_YEARS = re.compile(rf"(?:\b{_MORE}\s+({_NUM})\s*\+?|(?<![\w-])({_NUM})\s*(?:\+|or more\b))\s*(?:years?|yrs?)\b",
                             re.I)
_ADULT = re.compile(r"(?<![\w-])18(?!\w)\+?")

# The words that ask for nothing: whatever is not here, and is no covered figure or place, is left over.
_PLAIN = frozenset("""a an the this that our your we you i it its is are am be do does can could would will please
yes no ok okay required optional
able willing happy comfortable open
to in at on of for with from as and or
work working come coming commute office offices site onsite on-site hybrid schedule model setup arrangement role
position job team company
located based live living currently
relocate relocating relocation move moving""".split())
_FOR = {
    "willing_onsite": _PLAIN - {"from"},
    "willing_to_relocate": _PLAIN - {"from"},
    "at_least_18": _PLAIN | frozenset("at least years year old older age of or above have".split()),
    "years_experience": _PLAIN | frozenset("have experience professional relevant of".split()),
    "willing_to_travel": _PLAIN | frozenset("travel travelling traveling occasionally business".split()),
}
# With no limit and no places of the person's, the question is still accounted for word by word, so that a date or a
# start is left over however it is put. These ask nothing about when.
_ANYWHERE = frozenset("""headquarters hq in-office in-person person fully basis main local city area location
commutable distance setting environment regularly regular here visa plan planning if not reside proximity specified
requirement meet campus""".split())
_HOW_OFTEN = re.compile(r"(?i)\bfull[\s-]time\b|\b(?:a|per|each|every) (?:week|day)\b")
# A capital word is a place only where that is proven: the job's place or one the person gave, a name right before
# "office" and its like, or one after "relocate to". Any other word is left over, so no list of times is needed.
_NAME = r"[A-Z][A-Za-z'’-]*"
_BEFORE_A_SITE = re.compile(rf"((?:{_NAME}\s+)+)(?=(?i:offices?|site|location|area|campus|headquarters|hq)\b)")
_MOVED_TO = re.compile(rf"(?i:\b(?:relocat|mov)\w*\s+to)\s+(?:the\s+)?({_NAME}(?:\s+{_NAME})*)((?:,\s*{_NAME}(?:\s+{_NAME})*)*)")
_THEIR_PLACES = ("relocation_places", "work_location", "city", "state", "current_location", "country_of_residence")
_LETTERS = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*|\d+")


def _number(text) -> float | None:
    text = "" if text is None else str(text).strip().casefold()
    if text in _WORDS:
        return _WORDS[text]
    try:
        return float({"fifteen": "15", "twenty": "20"}.get(text, text))
    except ValueError:
        return None


def _listed(value) -> list[str]:
    """The places a list or a line names. In a list every entry counts, also "UK"."""
    if isinstance(value, list):
        return [name for item in value if len(name := str(item).split(",")[0].strip().casefold()) >= 2]
    return [name for item in str(value or "").split(",") if len(name := item.strip().casefold()) > 2]


def _find(name: str):
    """The name as whole words; a short one ("us", "uk") only in capitals, never the word "us"."""
    if len(name) <= 3:
        return re.compile(rf"(?<!\w){re.escape(name.upper())}(?!\w)")
    return re.compile(rf"(?i)(?<!\w){re.escape(name)}(?!\w)")


def _left_over(text: str, meaning: str) -> bool:
    return any(word.casefold() not in _FOR[meaning] for word in _LETTERS.findall(text))


def _without_places(text: str, facts: dict, place: str) -> str:
    """The text with the proven places taken out. In a title written in capitals a capital proves nothing."""
    words = _LETTERS.findall(text)[1:]
    if 2 * sum(word[0].isupper() for word in words) <= len(words):
        def moved(match) -> str:
            # After a comma only a country is part of the place: "Leeds, UK", never "Leeds, Sept".
            after = match[2].split(",")[1:]
            kept = next((n for n, part in enumerate(after) if not country(part.strip())), len(after))
            return f"{named(match)}{''.join(', ' + part.strip() for part in after[kept:])}"

        def named(match) -> str:
            found = match[1].split()
            # A word all in capitals and longer than a short name ("ASAP") is not struck.
            struck = next((n for n, word in enumerate(found) if len(word) > 3 and word.isupper()), len(found))
            return f"{match[0][: match.start(1) - match.start()]} . {' '.join(found[struck:])} "

        text = _MOVED_TO.sub(moved, _BEFORE_A_SITE.sub(named, text))
    for name in [*_listed(place), *(name for fact in _THEIR_PLACES for name in _listed(facts.get(fact)))]:
        text = _find(name).sub(" . ", text)
    return text


def _asks_no_more(text: str, facts: dict, place: str) -> bool:
    rest = _without_places(_HOW_OFTEN.sub(" . ", _NAMES.sub(" . ", text)), facts, place)
    return not any(word.casefold() not in _PLAIN | _ANYWHERE for word in _LETTERS.findall(rest))


def _proven(name: str, text: str, place: str, facts: dict) -> bool:
    """Whether a Yes is proven for one of the four questions that carry figures or places."""
    most = _number(facts.get("onsite_days_per_week_max"))
    wanted = _listed(facts.get("relocation_places"))
    limited = name == "willing_onsite" and most is not None and most < 5
    listed = name in ("willing_onsite", "willing_to_relocate") and bool(wanted)
    if name in ("willing_onsite", "willing_to_relocate"):
        compared = name == "willing_onsite" and most is not None and _DAYS_A_WEEK.search(text)
        if not limited and not listed and not compared:
            # No limit of the person's to hold the question against; still nothing of theirs says from when.
            return not _FIGURE.search(text) and _asks_no_more(text, facts, place)
    elif name == "years_experience" and not _ANY_NUMBER.search(text):
        return True
    rest = text
    if name == "willing_onsite":
        days = list(_DAYS_A_WEEK.finditer(rest))
        if len(days) == 1 and most is not None:
            word, low, high = (days[0][1] or "").casefold(), _number(days[0][2]), _number(days[0][3])
            top = high if high is not None else low
            if top <= most and not re.fullmatch(rf"{_MORE}|more than|less than|fewer than", word):
                rest = rest[: days[0].start()] + " . " + rest[days[0].end():]
        elif limited and not (re.search(r"(?i)\bhybrid\b", rest) and not _ANY_NUMBER.search(rest)):
            return False  # below five days, "on site" alone says nothing about how often
    if name == "at_least_18":
        rest, found = _ADULT.subn(" . ", rest)
        if not found:
            return False
    if name == "years_experience":
        years, have = list(_AT_LEAST_YEARS.finditer(rest)), _number(facts.get("years_experience"))
        if len(years) != 1 or have is None or have < _number(years[0][1] or years[0][2]):
            return False
        rest = rest[: years[0].start()] + " . " + rest[years[0].end():]
    if listed:
        goals = wanted if name == "willing_to_relocate" \
            else wanted + _listed(facts.get("city")) + _listed(facts.get("current_location"))[:1]
        named = False
        for goal in goals:  # "London, United Kingdom" says London; a country beside it is left over
            rest, found = _find(goal).subn(" . ", rest)
            named = named or bool(found)
        if not named and not any(_find(goal).search(place) for goal in goals):
            return False  # no place of theirs, in the question or the job
    return not _left_over(rest, name)


def judge(meaning, text: str, answer: str, facts: dict, place: str = "") -> str | None:
    """``answer`` as it may be given, or None: the person is asked.

    ``text`` is the question with its help and its options, ``place`` the job's.
    """
    name, negative = meaning.meaning, meaning.polarity == "negative"
    specific = bool(_FIGURE.search(text) or _ANY_NUMBER.search(text) or _WHEN.search(text))
    if answer != "yes":
        # A plain "No" from a fact stays; one that would answer a question turned round, with a figure, does not.
        return None if negative and specific else answer
    if name == "willing_to_travel":  # no fact covers how often or how far: only the plainest question
        return None if negative or _left_over(text, name) else answer
    if name in _FOR:
        if _WHEN.search(text) or negative and (specific or name == "willing_onsite" or facts.get("relocation_places")):
            return None
        return answer if _proven(name, text, place, facts) else None
    if name == "needs_sponsorship":  # "now or within two years": a time the person's need covers
        rest = _SPAN.sub(" ", _NAMES.sub(" ", text))
        return answer if not (_FIGURE.search(rest) or _ANY_NUMBER.search(rest) or _WHEN.search(rest)) else None
    return None if specific else answer


def is_particular(label: str) -> bool:
    """Whether a question is about one figure or place, so an answer to it says nothing about the next one."""
    words = _LETTERS.findall(label)
    return bool(_ANY_NUMBER.search(label)) or any(w[0].isupper() and w.casefold() not in _PLAIN for w in words[1:])
