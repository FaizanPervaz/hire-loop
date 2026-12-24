"""What the person's own details prove about a question the AI has split up (systemdesign §4). No AI here.

A skill is proven word for word by a line of the CV or the skills list. Where the person lives proves a Yes or a No
about being in named places. Anything else is None: the person, or a later step, decides; never a No from a gap.
"""

import re

from hireloop import groups, limits
from hireloop.countries import country as country_of
from hireloop.places import state_forms
from hireloop.text import decode

# A second thing asked, so that where the person lives does not answer it. It only ever refuses.
_SECOND = re.compile(r"(?i)\b(?:relocat\w*|commut\w*|willing|able|open to|can|could|would|will|comfortable|happy|prepared"
                    r"|plan(?:ning)?|prefer\w*|consider\w*|interested|attend\w*|come|travel\w*|days|weeks)\b")


def _words(part: str, text: str, *, exact: bool = False) -> bool:
    """``part`` as whole words in ``text``, a plural s aside."""
    stem = part[:-1] if not exact and part.lower().endswith("s") else part
    return bool(re.search(rf"(?<!\w){re.escape(stem)}{'' if exact else 's?'}(?![\w+#])", text,
                          0 if exact else re.I))


def _shows(part: str, text: str, listed: set, *, exact: bool) -> bool:
    """Whether a line of the CV shows the part: as whole words, its capitals where the part has them, and not as
    the first word of the line unless the person's skills list holds it ("React quickly to incidents")."""
    stem = part[:-1] if not exact and part.lower().endswith("s") else part
    for found in re.finditer(rf"(?<!\w){re.escape(stem)}{'' if exact else 's?'}(?![\w+#])", text,
                             0 if exact else re.I):
        same_capitals = all(there.isupper() for here, there in zip(stem, found[0]) if here.isupper())
        first_word = not re.search(r"\w", text[: found.start()])
        if same_capitals and (not first_word or part.casefold() in listed):
            return True
    return False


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
                      and _shows(part, line["text"], {name.casefold() for name in listed}, exact=short)), None)
        if found is None and degree == "none" and any(part.casefold() == name.casefold() for name in listed):
            found = "skills"
        if found is not None:
            shown.append(found)
    if not shown or (need == "all" and len(shown) < len(parts)):
        return None
    return list(dict.fromkeys(shown))


# Words that turn a group round or narrow it: the group's name alone is then not what is asked.
_TURNS = re.compile(r"(?i)\b(?:not|except|excluding|outside|but|other than)\b|n['\u2019]t\b")


def _in_group(name: str, label: str, home: str) -> bool | None:
    """``groups.inside``, only when the question asks about the group as it is: any word right before its name
    other than a plain link ("Western", "Southeast", "Central") leaves it open (arch D1)."""
    found = re.search(rf"(?i)(?<!\w){re.escape(name)}(?!\w)", label)
    if found is None or _TURNS.search(label) \
            or not re.search(r"(?i)(?:^|[/,(]|\b(?:in|the|within|or|and))\s*$", label[: found.start()]):
        return None
    return groups.inside(name, home)


def located(detail: dict, label: str, facts: dict) -> str | None:
    """"yes", "no" or None for "are you located in one of these places"."""
    places, label = detail.get("places"), decode(label)
    if not places or not isinstance(places, list) or detail.get("more") or _SECOND.search(label):
        return None
    if not all(isinstance(p, dict) and isinstance(p.get("name"), str) and _words(p["name"], label) for p in places):
        return None
    city, home = str(facts.get("city") or "").strip().casefold(), facts.get("country_of_residence")
    # "Portland, Maine" is not the Portland of a person in Oregon: what stands behind the city after a comma or in a
    # bracket must be their state, their country or another place the question names.
    state = str(facts.get("state") or "")
    ours = {*(state_forms(state) if home == "US" else {state.strip().casefold()}), *(p["name"].casefold() for p in places)}
    behind = re.findall(rf"(?<!\w)(?i:{re.escape(city)})(?!\w)\s*[,(]\s*([A-Z][\w.]*(?: [A-Z][\w.]*)*)", label) \
        if city else []
    elsewhere = any(word.rstrip(".").casefold() not in ours and country_of(word) != home for word in behind)
    for place in places:
        if city and place["name"].casefold() == city and place.get("country") in (home, None) and home \
                and not elsewhere:
            return "yes"
        if home and country_of(place["name"]) == home:
            return "yes"
    if city and any(place["name"].casefold() == city for place in places):
        return None  # spelled like their own city, in another country by the AI's word alone: never a "no"
    # Each place by itself: a country by its code, a group by the table. "no" only when every one is surely no.
    said = [_in_group(p["name"], label, home or "") if not (country_of(p["name"]) or p.get("country"))
            else (country_of(p["name"]) or p.get("country")) == home if home else None for p in places]
    if home and any(inside is True for inside, p in zip(said, places) if not (country_of(p["name"]) or p.get("country"))):
        return "yes"
    return "no" if home and all(inside is False for inside in said) else None
