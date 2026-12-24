"""What a fixed field may hold: a real e-mail, web address, year, phone number or country."""

import re
from urllib.parse import urlsplit

# ISO 3166-1 alpha-2. A name typed for one of these countries is turned into its code.
CODES = frozenset("""AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT
BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM
FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO
JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT
MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA
SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US
UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW""".split())
NAMES = {
    "united states": "US", "united states of america": "US", "usa": "US", "united kingdom": "GB", "uk": "GB",
    "great britain": "GB", "canada": "CA", "germany": "DE", "france": "FR", "india": "IN", "pakistan": "PK",
    "ireland": "IE", "netherlands": "NL", "spain": "ES", "portugal": "PT", "italy": "IT", "poland": "PL",
    "sweden": "SE", "switzerland": "CH", "australia": "AU", "new zealand": "NZ", "singapore": "SG", "japan": "JP",
    "china": "CN", "brazil": "BR", "mexico": "MX", "greece": "GR", "israel": "IL", "united arab emirates": "AE",
}
_LINKS = ("facts.linkedin", "facts.github", "facts.website")


def country(value: str) -> str | None:
    text = " ".join(value.replace(".", "").split())
    code = text.upper()
    return code if code in CODES else NAMES.get(text.casefold())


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
        return value if re.fullmatch(r"[+\d][\d\s().-]*", value) and len(re.sub(r"\D", "", value)) >= 7 else None
    if path in _LINKS:
        parts = urlsplit(value if "//" in value else f"https://{value}")
        ok = parts.scheme in ("http", "https") and "." in (parts.hostname or "") and not re.search(r"\s", value)
        return value if ok else None
    if path.endswith("_year"):
        return value if 1950 <= int(value) <= 2040 else None
    return value
