"""The countries and their names: the one list."""

import re
import unicodedata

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
def country(value: str) -> str | None:
    """The two letters for a country typed as its code or its usual name."""
    code = value.replace(".", "").strip().upper()
    return code if code in CODES else NAMES.get(_plain(value))


def country_name(code: str | None) -> str | None:
    """The usual name in words for a country's two letters; a value that is no code is returned as it is."""
    return _NAME_OF.get(code or "", code)


_NAME_OF: dict = {}
for _line in _TABLE.splitlines():
    for _entry in _line.split("|"):
        _NAME_OF[_entry[:2]] = _entry[3:].split(", ")[0]


# What a person calls themselves. A word listed for two countries is asked back, never guessed.
_PEOPLES = """AD Andorran|AE Emirati, Emirian|AF Afghan|AG Antiguan, Barbudan|AI Anguillan|AL Albanian|AM Armenian
AO Angolan|AQ Antarctic|AR Argentine, Argentinian, Argentinean|AS American Samoan|AT Austrian|AU Australian
AW Aruban|AX Alandic, Alander|AZ Azerbaijani, Azeri|BA Bosnian, Herzegovinian|BB Barbadian, Bajan|BD Bangladeshi
BE Belgian|BF Burkinabe|BG Bulgarian|BH Bahraini|BI Burundian|BJ Beninese|BL Barthelemois|BM Bermudian, Bermudan
BN Bruneian|BO Bolivian|BQ Bonairean|BR Brazilian|BS Bahamian|BT Bhutanese|BV Bouvet Islander|BW Motswana, Botswanan, Batswana
BY Belarusian|BZ Belizean|CA Canadian|CC Cocos Islander|CD Congolese|CF Central African|CG Congolese|CH Swiss
CI Ivorian, Ivoirian|CK Cook Islander|CL Chilean|CM Cameroonian|CN Chinese|CO Colombian|CR Costa Rican|CU Cuban
CV Cape Verdean, Cabo Verdean|CW Curacaoan|CX Christmas Islander|CY Cypriot|CZ Czech|DE German|DJ Djiboutian|DK Danish, Dane
DM Dominican|DO Dominican|DZ Algerian|EC Ecuadorian, Ecuadorean|EE Estonian|EG Egyptian|EH Sahrawi|ER Eritrean
ES Spanish, Spaniard|ET Ethiopian|FI Finnish, Finn|FJ Fijian|FK Falkland Islander|FM Micronesian|FO Faroese|FR French
GA Gabonese|GB British, Briton, English, Scottish, Welsh, Northern Irish|GD Grenadian|GE Georgian|GF French Guianese
GG Channel Islander|GH Ghanaian|GI Gibraltarian|GL Greenlandic, Greenlander|GM Gambian|GN Guinean|GP Guadeloupean
GQ Equatorial Guinean, Equatoguinean, Guinean|GR Greek|GS South Georgian|GT Guatemalan|GU Guamanian|GW Bissau Guinean, Guinean
GY Guyanese|HK Hong Konger, Hongkonger|HM Heard Islander|HN Honduran|HR Croatian, Croat|HT Haitian|HU Hungarian
ID Indonesian|IE Irish|IL Israeli|IM Manx|IN Indian|IO Chagossian|IQ Iraqi|IR Iranian|IS Icelandic, Icelander|IT Italian
JE Channel Islander|JM Jamaican|JO Jordanian|JP Japanese|KE Kenyan|KG Kyrgyz, Kyrgyzstani|KH Cambodian|KI I Kiribati
KM Comorian|KN Kittitian, Nevisian|KP North Korean, Korean|KR South Korean, Korean|KW Kuwaiti|KY Caymanian
KZ Kazakh, Kazakhstani|LA Lao, Laotian|LB Lebanese|LC Saint Lucian|LI Liechtensteiner|LK Sri Lankan|LR Liberian
LS Basotho, Mosotho|LT Lithuanian|LU Luxembourger, Luxembourgish|LV Latvian|LY Libyan|MA Moroccan|MC Monegasque, Monacan
MD Moldovan|ME Montenegrin|MF Saint Martiner|MG Malagasy|MH Marshallese|MK Macedonian|ML Malian|MM Burmese
MN Mongolian|MO Macanese|MP Northern Mariana Islander|MQ Martinican|MR Mauritanian|MS Montserratian|MT Maltese
MU Mauritian|MV Maldivian|MW Malawian|MX Mexican|MY Malaysian|MZ Mozambican|NA Namibian|NC New Caledonian|NE Nigerien
NF Norfolk Islander|NG Nigerian|NI Nicaraguan|NL Dutch|NO Norwegian|NP Nepali, Nepalese|NR Nauruan|NU Niuean
NZ New Zealander, Kiwi|OM Omani|PA Panamanian|PE Peruvian|PF French Polynesian|PG Papua New Guinean|PH Filipino, Filipina, Philippine
PK Pakistani|PL Polish, Pole|PM Saint Pierrais|PN Pitcairn Islander|PR Puerto Rican|PS Palestinian|PT Portuguese|PW Palauan
PY Paraguayan|QA Qatari|RE Reunionese|RO Romanian|RS Serbian, Serb|RU Russian|RW Rwandan|SA Saudi, Saudi Arabian
SB Solomon Islander|SC Seychellois|SD Sudanese|SE Swedish, Swede|SG Singaporean|SH Saint Helenian|SI Slovenian, Slovene
SJ Svalbard resident|SK Slovak, Slovakian|SL Sierra Leonean|SM Sammarinese|SN Senegalese|SO Somali, Somalian|SR Surinamese
SS South Sudanese|ST Sao Tomean|SV Salvadoran, Salvadorean|SX Sint Maartener|SY Syrian|SZ Swazi|TC Turks and Caicos Islander
TD Chadian|TF French Southern Territories national|TG Togolese|TH Thai|TJ Tajik, Tajikistani|TK Tokelauan|TL Timorese, East Timorese|TM Turkmen
TN Tunisian|TO Tongan|TR Turkish, Turk|TT Trinidadian, Tobagonian|TV Tuvaluan|TW Taiwanese|TZ Tanzanian|UA Ukrainian
UG Ugandan|UM US Minor Outlying Islander|US American|UY Uruguayan|UZ Uzbek, Uzbekistani|VA Vatican|VC Vincentian|VE Venezuelan
VG Virgin Islander|VI Virgin Islander|VN Vietnamese|VU Ni Vanuatu|WF Wallisian|WS Samoan|YE Yemeni|YT Mahoran
ZA South African|ZM Zambian|ZW Zimbabwean"""

NATIONALITIES: dict = {}
for _line in _PEOPLES.splitlines():
    for _entry in _line.split("|"):
        for _word in _entry[3:].split(", "):
            NATIONALITIES.setdefault(_plain(_word), []).append(_entry[:2])


def of_nationality(value: str) -> list[str]:
    """The countries a nationality may mean: none, one, or several that the person must choose between.

    "Pakistani", "Pakistani citizen", "citizen of Pakistan".
    """
    plain = _plain(value)
    said = re.sub(r"^(?:a )?(?:citizen|national) of (?:the )?", "", plain)
    said = re.sub(r" (?:citizen|citizenship|nationality|passport holder|passport)$", "", said)
    if said != plain and said in NAMES:
        return [NAMES[said]]
    return list(NATIONALITIES.get(said) or NATIONALITIES.get(re.sub(r" national$", "", said), []))


_DIAL = re.compile(r"\(?\+\d{1,4}(?:[ -]\d{2,4})?(?![\w%])\)?")


def dial_list(labels: list[str]) -> bool:
    """Whether the choices of a box are dial codes: most of them one code, alone or with a country before or behind it.

    Most, not all: a list of the whole world holds names no table knows. "+5 years", "UTC +5" are none.
    """
    labels = [label for label in labels if label.strip() and "+" in label or re.search(r"\d", label)]
    fits = 0
    for label in labels:
        rest, codes = _DIAL.subn(" ", label)
        rest = re.sub(r"[^\w\s'\u2019().,&-]", " ", rest).strip(" -,.()")  # flags and signs
        fits += codes == 1 and (not rest or country(rest) is not None)
    return len(labels) > 1 and 2 * fits > len(labels)
