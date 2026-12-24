"""Whether two ways of writing a place name the same one. Geography only: no page or company knowledge.

"San Francisco, CA, USA" is "San Francisco, California, United States". A city must be the same word
for word; only the country's usual names and a US state's postal code are taken as equal. Anything
else is another place: never the nearest one.
"""

from hireloop.countries import country
from hireloop.text import normalise

_US = {"us", "usa", "u s", "u s a", "united states", "united states of america"}
_STATES = dict(zip(
    ("alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois "
     "indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri "
     "montana nebraska nevada").split()
    + ["new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota"]
    + "ohio oklahoma oregon pennsylvania".split()
    + ["rhode island", "south carolina", "south dakota"]
    + "tennessee texas utah vermont virginia washington".split()
    + ["west virginia", "wisconsin", "wyoming", "district of columbia"],
    ("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok "
     "or pa ri sc sd tn tx ut vt va wa wv wi wy dc").split()))


def same_place(offered: str, wanted: str) -> bool:
    """Both written "city, region, country"; the region may be left out of one only if both leave it out."""
    a, b = ([normalise(part, "") for part in text.split(",")] for text in (offered, wanted))
    if len(a) != len(b) or len(a) < 2 or not a[0] or a[0] != b[0]:
        return False
    if a[-1] in _US and b[-1] in _US:
        return all(x == y or _STATES.get(x) == y or _STATES.get(y) == x for x, y in zip(a[1:-1], b[1:-1]))
    return a[1:] == b[1:]


def fitting(offered: list[str], wanted: str) -> list[int]:
    """Which offered places are the wanted "city[, region], country": the city first and the person's country
    last; of several, those that also name their region. A city without a country fits nothing."""
    want = [normalise(part, "") for part in wanted.split(",")]
    home = country(wanted.rsplit(",", 1)[-1].strip())
    if len(want) < 2 or not want[0] or not home:
        return []
    found = {}
    for index, text in enumerate(offered):
        parts = [normalise(part, "") for part in text.split(",")]
        if len(parts) > 1 and parts[0] == want[0] and country(text.rsplit(",", 1)[-1].strip()) == home:
            found[index] = parts[1:-1]
    if len(found) > 1 and len(want) > 2:
        region = {want[1], _STATES.get(want[1], want[1])}
        found = {i: middle for i, middle in found.items() if region & {_STATES.get(x, x) for x in middle} | region & set(middle)}
    return list(found)


def queries(wanted: str) -> list[str]:
    """What to type into a place search, narrowest last: a list may show other countries for a city alone."""
    parts = [part.strip() for part in wanted.split(",") if part.strip()]
    if is_address(wanted):  # street and city first: a street alone is in many cities
        return [f"{parts[0]}, {parts[1]}", parts[0], wanted]
    found = [parts[0]] if parts else [wanted]
    if len(parts) == 3 and normalise(parts[2], "") in _US:
        region = normalise(parts[1], "")
        code = _STATES.get(region) or (region if region in _STATES.values() else "")
        if code:
            found.append(f"{parts[0]}, {code.upper()}")
    if len(parts) > 1:
        found.append(wanted)
    return found


# Postal short forms of street words: the same street either way.
_STREET_WORDS = {"st": "street", "ave": "avenue", "av": "avenue", "rd": "road", "blvd": "boulevard", "dr": "drive",
                 "ln": "lane", "ct": "court", "pl": "place", "hwy": "highway", "sq": "square", "pkwy": "parkway"}


def _words(text: str) -> list[str]:
    return [_STREET_WORDS.get(word, word) for word in normalise(text, "").split()]


def is_address(text: str) -> bool:
    """A street address: its first part holds a house number, before or after the street."""
    return "," in text and any(c.isdigit() for c in text.split(",")[0])


def _postcode(parts: list[str]) -> str:
    """The words with digits after the street; a US "+4" after five digits is not part of the code compared."""
    words = [word for part in parts for word in _words(part) if any(c.isdigit() for c in word)]
    return words[0] if words and len(words[0]) == 5 and words[0].isdigit() else "".join(words)


def _town(part: str) -> tuple[str, str | None]:
    """(the whole town named by one part, the US state named with it)."""
    words = [word for word in _words(part) if not any(c.isdigit() for c in word)]
    for size in (3, 2, 1):
        tail = " ".join(words[-size:])
        code = _STATES.get(tail) or (tail if tail in _STATES.values() else None)
        if code and len(words) >= size:
            return " ".join(words[:-size]), code
    return " ".join(words), None


def same_address(offered: str, wanted: str) -> bool:
    """`wanted` is "house and street, city, [region] [postcode], country". The same street and number, the same
    town as a whole (or the same postcode), in the US the same state, and the same country. A street alone is
    nothing."""
    mine, theirs = ([part.strip() for part in text.split(",") if part.strip()] for text in (wanted, offered))
    if len(mine) < 2 or len(theirs) < 2 or _words(mine[0]) != _words(theirs[0]):
        return False
    home = country(mine[-1]) if len(mine) > 2 else None
    if home and country(theirs[-1]) != home:
        return False
    my_rest, their_rest = (mine[1:-1] if home else mine[1:]), (theirs[1:-1] if home else theirs[1:])
    code, their_code = _postcode(my_rest), _postcode(their_rest)
    if code and their_code and code != their_code:
        return False
    town = " ".join(_words(my_rest[0])) if my_rest else ""
    if home == "US":  # a town named like a state (Delaware, Ohio) is not the state
        states = [{found for part in rest if " ".join(_words(part)) != town and (found := _town(part)[1])}
                  for rest in (my_rest[1:], their_rest)]
        if all(states) and not states[0] & states[1]:
            return False
    if code and code == their_code:
        return True
    return bool(town) and any(town in (" ".join(_words(part)), _town(part)[0]) for part in their_rest)
