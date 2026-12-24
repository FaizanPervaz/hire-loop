"""Groups of countries a question may name (ini-51r.46 D, arch): each with who is surely in, who is disputed,
and, everything else, who is surely out. Disputed means the box stays open. The EU and the EEA are exact."""

_EU = "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split()
_EEA = _EU + ["IS", "LI", "NO"]
_EUROPE = _EEA + "GB CH AL AD BY BA MD MC ME MK RS SM UA VA XK GI FO IM JE GG AX SJ".split()
_EDGE = "TR RU GE AM AZ KZ GL".split()  # partly in Europe
_CENTRAL_ASIA = "PK AF KZ KG UZ TM TJ".split()  # Pakistan, Afghanistan and Central Asia
_MIDDLE_EAST = "SA AE QA KW BH OM YE JO LB SY IQ IL PS IR".split()
_AFRICA = ("DZ AO BJ BW BF BI CM CV CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU "
           "MA MZ NA NE NG RW ST SN SC SL SO ZA SS SD TZ TG TN UG ZM ZW EH").split()
_EAST_ASIA = "CN JP KR TW HK MO MN KP".split()
_SOUTH_EAST = "MM TH VN LA KH MY SG ID PH BN TL".split()
_SOUTH_ASIA = "IN PK BD LK NP BT MV".split()
_PACIFIC = "AU NZ PG FJ SB VU NC PF WS TO KI TV NR FM MH PW GU AS MP CK NU TK".split()
_CENTRAL_AMERICA = "GT BZ SV HN NI CR PA".split()
_CARIBBEAN = "CU DO HT JM TT BB BS GD LC VC AG DM KN PR AW CW KY BM VI VG TC".split()
_SOUTH_AMERICA = "AR BO BR CL CO EC GY PY PE SR UY VE".split()
_OVERSEAS = "GF GP MQ RE YT PM BL MF NC PF WF FK".split()  # tied to a European state, far from Europe


def _group(surely, disputed=()) -> tuple[frozenset, frozenset]:
    return frozenset(surely) - frozenset(disputed), frozenset(disputed)


_GROUPS = {
    ("european union", "eu"): _group(_EU, _OVERSEAS),
    ("eea", "european economic area"): _group(_EEA, _OVERSEAS),
    ("europe",): _group(_EUROPE, _EDGE + _OVERSEAS),
    ("emea",): _group(_EUROPE + _MIDDLE_EAST + _AFRICA + ["TR", "RU", "GE", "AM", "AZ"], _CENTRAL_ASIA + _OVERSEAS),
    ("middle east",): _group(_MIDDLE_EAST, _CENTRAL_ASIA + ["EG", "TR", "CY"]),
    ("mena", "middle east and north africa"): _group(_MIDDLE_EAST + ["EG", "LY", "TN", "DZ", "MA"],
                                                     _CENTRAL_ASIA + ["SD", "MR", "TR", "CY", "EH"]),
    ("apac", "asia pacific", "asia-pacific"): _group(
        _EAST_ASIA + _SOUTH_EAST + ["IN", "BD", "LK", "NP", "BT", "MV"] + _PACIFIC, _CENTRAL_ASIA + ["RU", "IR"]),
    ("asia",): _group(_EAST_ASIA + _SOUTH_EAST + _SOUTH_ASIA + _CENTRAL_ASIA + _MIDDLE_EAST,
                      ["RU", "TR", "GE", "AM", "AZ", "EG", "CY"]),
    ("south asia",): _group(_SOUTH_ASIA, ["AF", "IR"]),
    ("africa",): _group(_AFRICA),
    ("north america",): _group(["US", "CA"], ["MX", "GL", "BM", "PR"] + _CENTRAL_AMERICA + _CARIBBEAN),
    ("latin america", "latam"): _group(["MX", "AR", "BO", "BR", "CL", "CO", "EC", "PY", "PE", "UY", "VE", "CU", "DO"],
                                       _CENTRAL_AMERICA + _CARIBBEAN + ["GY", "SR", "GF"]),
    ("south america",): _group(_SOUTH_AMERICA, ["GF", "FK", "PA"]),
}
_BY_NAME = {name: sides for names, sides in _GROUPS.items() for name in names}


def inside(name: str, country: str) -> bool | None:
    """Whether the country is in the group: True, False, or None when disputed or the group is not known."""
    sides = _BY_NAME.get(" ".join(name.casefold().replace("the ", " ").split()))
    if sides is None or not country:
        return None
    surely, disputed = sides
    return None if country in disputed else country in surely
