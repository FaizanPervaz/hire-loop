"""Whether two ways of writing a place name the same one. Geography only: no page or company knowledge.

"San Francisco, CA, USA" is "San Francisco, California, United States". A city must be the same word
for word; only the country's usual names and a US state's postal code are taken as equal. Anything
else is another place: never the nearest one.
"""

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


def _postcode(text: str) -> str | None:
    found = [word for word in _words(text)[1:] if word.isdigit() and len(word) == 5]  # not the house number
    return found[0] if found else None


def is_address(text: str) -> bool:
    """A street address: it starts with a house number."""
    return text[:1].isdigit() and "," in text


def same_address(offered: str, wanted: str) -> bool:
    """`wanted` is "house and street, city, region postcode, country". The suggestion must begin with the same
    house and street and then name the same city; where both give a postcode it must be the same."""
    parts = wanted.split(",")
    if len(parts) < 2:
        return False
    start = _words(parts[0]) + _words(parts[1])
    if _words(offered)[: len(start)] != start:
        return False
    here, there = (normalise(text.split(",")[-1], "") for text in (wanted, offered))
    if len(parts) > 3 and here != there and not (here in _US and there in _US):
        return False  # the same street in another country
    mine, theirs = _postcode(wanted), _postcode(offered)
    return not (mine and theirs) or mine == theirs
