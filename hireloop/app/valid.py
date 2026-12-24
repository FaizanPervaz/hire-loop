"""What a fixed field may hold: a real e-mail, web address, year, phone number or country."""

import re
import unicodedata
from urllib.parse import urlsplit

# ISO 3166-1 alpha-2. A name typed for one of these countries is turned into its code.
CODES = frozenset("""AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT
BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM
FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO
JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT
MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA
SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US
UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW""".split())
_TABLE = """AD Andorra|AE United Arab Emirates, UAE, Emirates|AF Afghanistan|AG Antigua and Barbuda|AI Anguilla|AL Albania|AM Armenia
AO Angola|AQ Antarctica|AR Argentina|AS American Samoa|AT Austria|AU Australia|AW Aruba|AX Aland Islands|AZ Azerbaijan
BA Bosnia and Herzegovina, Bosnia|BB Barbados|BD Bangladesh|BE Belgium|BF Burkina Faso|BG Bulgaria|BH Bahrain|BI Burundi
BJ Benin|BL Saint Barthelemy|BM Bermuda|BN Brunei, Brunei Darussalam|BO Bolivia|BQ Caribbean Netherlands, Bonaire
BR Brazil|BS Bahamas|BT Bhutan|BV Bouvet Island|BW Botswana|BY Belarus|BZ Belize|CA Canada|CC Cocos Islands, Cocos Keeling Islands
CD Democratic Republic of the Congo, DR Congo, DRC, Congo Kinshasa|CF Central African Republic|CG Republic of the Congo, Congo, Congo Brazzaville
CH Switzerland|CI Cote d Ivoire, Ivory Coast|CK Cook Islands|CL Chile|CM Cameroon|CN China|CO Colombia|CR Costa Rica|CU Cuba
CV Cape Verde, Cabo Verde|CW Curacao|CX Christmas Island|CY Cyprus|CZ Czechia, Czech Republic|DE Germany|DJ Djibouti|DK Denmark
DM Dominica|DO Dominican Republic|DZ Algeria|EC Ecuador|EE Estonia|EG Egypt|EH Western Sahara|ER Eritrea|ES Spain|ET Ethiopia
FI Finland|FJ Fiji|FK Falkland Islands|FM Micronesia|FO Faroe Islands|FR France|GA Gabon
GB United Kingdom, UK, Great Britain, Britain, England, Scotland, Wales, Northern Ireland|GD Grenada|GE Georgia|GF French Guiana
GG Guernsey|GH Ghana|GI Gibraltar|GL Greenland|GM Gambia|GN Guinea|GP Guadeloupe|GQ Equatorial Guinea|GR Greece
GS South Georgia and the South Sandwich Islands|GT Guatemala|GU Guam|GW Guinea Bissau|GY Guyana|HK Hong Kong
HM Heard Island and McDonald Islands|HN Honduras|HR Croatia|HT Haiti|HU Hungary|ID Indonesia|IE Ireland, Republic of Ireland
IL Israel|IM Isle of Man|IN India|IO British Indian Ocean Territory|IQ Iraq|IR Iran|IS Iceland|IT Italy|JE Jersey|JM Jamaica
JO Jordan|JP Japan|KE Kenya|KG Kyrgyzstan|KH Cambodia|KI Kiribati|KM Comoros|KN Saint Kitts and Nevis|KP North Korea
KR South Korea, Korea, Republic of Korea|KW Kuwait|KY Cayman Islands|KZ Kazakhstan|LA Laos|LB Lebanon|LC Saint Lucia|LI Liechtenstein
LK Sri Lanka|LR Liberia|LS Lesotho|LT Lithuania|LU Luxembourg|LV Latvia|LY Libya|MA Morocco|MC Monaco|MD Moldova|ME Montenegro
MF Saint Martin|MG Madagascar|MH Marshall Islands|MK North Macedonia, Macedonia|ML Mali|MM Myanmar, Burma|MN Mongolia|MO Macau, Macao
MP Northern Mariana Islands|MQ Martinique|MR Mauritania|MS Montserrat|MT Malta|MU Mauritius|MV Maldives|MW Malawi|MX Mexico
MY Malaysia|MZ Mozambique|NA Namibia|NC New Caledonia|NE Niger|NF Norfolk Island|NG Nigeria|NI Nicaragua|NL Netherlands, Holland
NO Norway|NP Nepal|NR Nauru|NU Niue|NZ New Zealand|OM Oman|PA Panama|PE Peru|PF French Polynesia|PG Papua New Guinea
PH Philippines|PK Pakistan|PL Poland|PM Saint Pierre and Miquelon|PN Pitcairn Islands|PR Puerto Rico|PS Palestine|PT Portugal
PW Palau|PY Paraguay|QA Qatar|RE Reunion|RO Romania|RS Serbia|RU Russia, Russian Federation|RW Rwanda|SA Saudi Arabia, KSA
SB Solomon Islands|SC Seychelles|SD Sudan|SE Sweden|SG Singapore|SH Saint Helena|SI Slovenia|SJ Svalbard and Jan Mayen|SK Slovakia
SL Sierra Leone|SM San Marino|SN Senegal|SO Somalia|SR Suriname|SS South Sudan|ST Sao Tome and Principe|SV El Salvador
SX Sint Maarten|SY Syria|SZ Eswatini, Swaziland|TC Turks and Caicos Islands|TD Chad|TF French Southern Territories|TG Togo
TH Thailand|TJ Tajikistan|TK Tokelau|TL Timor Leste, East Timor|TM Turkmenistan|TN Tunisia|TO Tonga|TR Turkey, Turkiye
TT Trinidad and Tobago|TV Tuvalu|TW Taiwan|TZ Tanzania|UA Ukraine|UG Uganda|UM US Minor Outlying Islands
US United States, United States of America, USA, US of A, America|UY Uruguay|UZ Uzbekistan|VA Vatican City, Vatican|VC Saint Vincent and the Grenadines
VE Venezuela|VG British Virgin Islands|VI US Virgin Islands|VN Vietnam, Viet Nam|VU Vanuatu|WF Wallis and Futuna|WS Samoa|YE Yemen
YT Mayotte|ZA South Africa|ZM Zambia|ZW Zimbabwe"""


def _plain(name: str) -> str:
    """A name for comparing: no accents, dots, apostrophes or leading "the"; "&" read as "and"."""
    text = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    text = text.casefold().replace("&", " and ").replace(".", "")
    text = " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())
    text = re.sub(r"^the ", "", text)
    return re.sub(r"^st ", "saint ", text)


NAMES = {_plain(name): entry[:2] for line in _TABLE.splitlines() for entry in line.split("|")
         for name in entry[3:].split(", ")}
_LINKS = ("facts.linkedin", "facts.github", "facts.website")


def country(value: str) -> str | None:
    """The two letters for a country typed as its code or its usual name."""
    code = value.replace(".", "").strip().upper()
    return code if code in CODES else NAMES.get(_plain(value))


def _phone(value: str) -> bool:
    """A number as people write one: digits with spaces, dots, dashes, brackets or slashes, "+" only in front."""
    text = value.strip()
    if not re.fullmatch(r"\(?\+?[\d\s().\-/\u2010-\u2015]+", text) or "+" in text.lstrip("(")[1:]:
        return False
    return 7 <= len(re.sub(r"\D", "", text)) <= 15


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
        return value if _phone(value) else None
    if path in _LINKS:
        parts = urlsplit(value if "//" in value else f"https://{value}")
        ok = parts.scheme in ("http", "https") and "." in (parts.hostname or "") and not re.search(r"\s", value)
        return value if ok else None
    if path.endswith("_year"):
        return value if 1950 <= int(value) <= 2040 else None
    return value
