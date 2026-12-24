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
    found = [parts[0]] if parts else [wanted]
    if len(parts) == 3 and normalise(parts[2], "") in _US:
        region = normalise(parts[1], "")
        code = _STATES.get(region) or (region if region in _STATES.values() else "")
        if code:
            found.append(f"{parts[0]}, {code.upper()}")
    if len(parts) > 1:
        found.append(wanted)
    return found
