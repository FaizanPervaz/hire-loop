"""A yes or no from the person's details to a question that holds a number or a limit.

Safety, not reading: it can only take an answer back, or turn a Yes into a No where the person's own maximum
shows it. It is given only when the figure can be compared with what the person gave; otherwise they are asked.
"""

import re

_WORDS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_NUM = r"(?:\d+(?:[.,]\d+)*|" + "|".join(_WORDS) + r"|fifteen|twenty)"
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
_MORE = r"(?:at least|a minimum of|minimum(?: of)?|min\.?)"
_CAP = r"(?:up to|a maximum of|maximum(?: of)?|max\.?|no more than|not more than|at most)"
_OTHER = r"(?:more than|less than|fewer than|over|under|within|before|no later than)"
_UNIT = r"(?:days?|hours?|years?|yrs?|months?|weeks?|percent|%|usd|eur|gbp|pkr|inr)"
# A number that bounds something: with a unit, a word of comparison, a currency sign or a date. "H-1B", "401(k)" are
# names.
_FIGURE = re.compile(
    rf"(?<![\w-]){_NUM}\s*(?:\+|(?:-|–|to|or)\s*{_NUM})?[\s-]*(?:full\s+)?{_UNIT}(?!\w)"
    rf"|\b(?:{_MORE}|{_CAP}|{_OTHER})\s+{_NUM}(?!\w)"
    rf"|[$€£₹]\s?\d|(?<![\w-])\d+\s*\+|\b{_NUM}\s+or\s+(?:more|older|above)\b"
    rf"|\b{_MONTH}\s+\d{{1,4}}\b|\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b", re.I)
_DAYS = re.compile(rf"(?:\b({_MORE}|{_CAP}|more than|less than|fewer than)\s+)?(?<![\w-])({_NUM})"
                   rf"(?:\s*(?:-|–|to|or)\s*({_NUM}))?\s*(\+|or more)?\s*(?:full[\s-]+)?days?(?!\w)", re.I)
_YEARS = re.compile(rf"(?:\b({_MORE})\s+)?(?<![\w-])({_NUM})\s*(\+|or more)?\s*(?:full\s+)?(?:years?|yrs?)(?!\w)", re.I)
_NOT = re.compile(r"\b(?:not|unable|cannot|can't|never)\b", re.I)
# A place a question names: after "relocate to", "based in", as "our London office" or "Berlin-based".
_PLACE = re.compile(
    r"\b(?i:relocat\w*|move|moving|based|located|living|live|commute|office|hub)\b[^.?!]{0,30}?"
    r"\b(?i:to|in|at|near|into)\s+(?:(?i:the|our|a)\s+)?([A-Z][\w'-]{2,})"
    r"|\b(?i:our|the)\s+([A-Z][\w'-]{2,})\s+(?i:office|hub|headquarters|hq|campus)\b"
    r"|\b([A-Z][\w'-]{2,})[- ]based\b")
_NO_PLACE = {"office", "our", "the", "this", "hybrid", "role", "team", "person", "you", "are", "monday", "friday"}
_WORK_STATUS = ("work_authorized", "needs_sponsorship", "authorized_without_sponsorship")
# The whole working week, said without a digit.
_FULL_WEEK = re.compile(r"\b(?:fully[\s-]+(?:on[\s-]?site|in[\s-](?:the[\s-])?office)|full[\s-]?time (?:in|at|from) (?:the|our) "
                        r"office|(?:on[\s-]?site|in[\s-](?:the[\s-])?office) (?:full[\s-]?time|every ?day|daily)|"
                        r"(?:every day|daily) (?:in|at) (?:the|our) office|all week (?:in|at) (?:the|our) office)\b", re.I)
_LONGER = re.compile(r"\b(?:a|per|each|every) (?:month|fortnight|quarter|year)\b|\bmonthly\b|\bbi-?weekly\b", re.I)


def _number(text) -> float | None:
    text = "" if text is None else str(text).strip().casefold()
    if text in _WORDS:
        return _WORDS[text]
    try:
        return float({"fifteen": "15", "twenty": "20"}.get(text, text))
    except ValueError:
        return None


def _listed(value) -> list[str]:
    """The places a list or a line names; a state's two letters alone say nothing."""
    items = value if isinstance(value, list) else str(value or "").split(",")
    return [name for item in items if len(name := str(item).split(",")[0].strip().casefold()) > 2]


def _elsewhere(name: str, text: str, place: str, facts: dict) -> bool:
    """Whether a Yes to moving or working on site may mean a place the person did not say they would move to."""
    wanted = _listed(facts.get("relocation_places"))
    if not wanted:
        return False  # no list: willing means willing
    good = wanted + _listed(facts.get("city")) + _listed(facts.get("current_location"))[:1]
    held = lambda words: any(re.search(rf"(?<!\w){re.escape(one)}(?!\w)", words.casefold()) for one in good)  # noqa: E731
    if held(text):
        return False
    if any(word.casefold() not in _NO_PLACE for found in _PLACE.finditer(text) for word in found.groups() if word):
        return True
    if place:
        return not held(place)
    return name == "willing_to_relocate"  # where to is not said at all: only moving depends on it


def judge(meaning, text: str, answer: str, facts: dict, place: str = "") -> str | None:
    """"yes" or "no" as it may be given, or None: the person is asked.

    ``text`` is the question with its help and its options, ``place`` the job's. A box to agree to is the person's
    when it holds a figure.
    """
    if answer == "yes" and meaning.meaning in ("willing_to_relocate", "willing_onsite") \
            and _elsewhere(meaning.meaning, text, place, facts):
        return None
    if meaning.meaning in ("willing_onsite", "role_terms_ack"):
        text = _FULL_WEEK.sub(" 5 days on site ", text)
    figures = [found.group(0) for found in _FIGURE.finditer(text)]
    if not figures:
        return answer
    if meaning.meaning in _WORK_STATUS and all(re.search(r"year|month|week", f, re.I) for f in figures):
        return answer  # "now or within two years": a time, which the reading of the question already weighs
    if meaning.polarity == "negative":
        return None
    name = meaning.meaning
    if name == "willing_onsite" and answer == "yes" and not _NOT.search(text):
        return _on_site(text, _number(facts.get("onsite_days_per_week_max")))
    if answer == "no":
        return answer
    if name == "at_least_18":  # the fact says 18 or older, and no more than that
        ages = [_number(n) for f in figures for n in re.findall(r"\d+", f)]
        return answer if ages and all(n is not None and n <= 18 for n in ages) else None
    if name == "years_experience" and len(figures) == 1 and not _NOT.search(text):
        wanted = _YEARS.search(text)
        have = _number(facts.get("years_experience"))
        if wanted and have is not None and not re.search(rf"(?:{_CAP}|less than|fewer than)\s", text, re.I):
            return answer if have >= _number(wanted[2]) else None
    return None


def _on_site(text: str, most: float | None) -> str | None:
    days = list(_DAYS.finditer(text))
    # One figure, in days: anything else beside it (a percent, a date) cannot be compared.
    if most is None or len(days) != 1 or _FIGURE.search(_DAYS.sub(" ", text)) or _LONGER.search(text):
        return None  # days a month are not days a week
    word, low, high = (days[0][1] or "").casefold(), _number(days[0][2]), _number(days[0][3])
    between = re.search(rf"\bbetween\s+({_NUM})\s+and\s+({_NUM})\s+days?", text, re.I)
    if between:
        low, high = _number(between[1]), _number(between[2])
    top = high if high is not None else low
    if re.fullmatch(_CAP, word):
        return "yes" if top <= most else None
    if word in ("less than", "fewer than"):
        return None
    if word == "more than":
        low += 1
        top = max(top, low)
    if top <= most:
        return "yes"
    return "no" if low > most else None
