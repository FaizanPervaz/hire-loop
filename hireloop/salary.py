"""Which of the person's salary lines a form asks for, and what may stand in its box. Nothing is ever converted
between currencies: not with a rate, not at all. The one currency list for the screen and for forms is here."""

import re

from hireloop.countries import country_name

CODES = ("USD", "EUR", "GBP", "CAD", "AUD", "PKR", "INR", "AED", "SAR", "SGD", "CHF", "NPR", "LKR")
EURO = ("AT", "BE", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT",
        "SI", "SK")
# The currency of a country, for what the screen shows first and where a form names none.
CURRENCY_OF = {"PK": "PKR", "IN": "INR", "GB": "GBP", "US": "USD", "CA": "CAD", "AU": "AUD", "AE": "AED",
               "SG": "SGD", "CH": "CHF", "SA": "SAR", "NP": "NPR", "LK": "LKR"} | {code: "EUR" for code in EURO}
_DOLLAR_OF = {"US": "USD", "CA": "CAD", "AU": "AUD", "SG": "SGD"}
_RUPEE_OF = {"PK": "PKR", "IN": "INR", "NP": "NPR", "LK": "LKR"}
_WORDS = {"USD": r"\busd\b|us ?\$|\bus dollars?\b", "EUR": r"\beur\b|\u20ac|\beuros?\b",
          "GBP": r"\bgbp\b|\u00a3|\bpounds? sterling\b", "CAD": r"\bcad\b|\bc\$", "AUD": r"\baud\b|\ba\$",
          "PKR": r"\bpkr\b", "INR": r"\binr\b|\u20b9", "AED": r"\baed\b|\bdirhams?\b", "SAR": r"\bsar\b|\briyals?\b",
          "SGD": r"\bsgd\b", "CHF": r"\bchf\b", "NPR": r"\bnpr\b", "LKR": r"\blkr\b"}
_RUPEES = r"\brupees?\b|\brs\b\.?|\blpa\b|\blakhs?\b"  # whose rupee: the job's country's, else the person's own
_PERIODS = {"year": r"\b(?:annual(?:ly)?|yearly|per (?:year|annum)|a year|p\.?a\.?)(?!\w)",
            "month": r"\b(?:monthly|per month|a month)\b", "hour": r"\b(?:hourly|per hour|an hour)\b",
            "day": r"\b(?:daily|per day|a day|day rate)\b"}
_NET = r"\bnet\b|\bafter tax(?:es)?\b|take[- ]home"
# A unit the form counts in divides only where it is plainly said to be the box's own ("in lakhs", "(k)", "k USD",
# "LPA") and nothing speaks against it. Any other trace of a unit leaves the box empty: in doubt, neither figure.
_CUR = r"(?:usd|eur|gbp|pkr|inr|cad|aud|aed|sar|sgd|chf|npr|lkr)"
_PLAIN_UNITS = ((r"\bin (?:lakhs?|lacs?)\b|\blpa\b", 100_000), (r"\bin crores?\b", 10_000_000),
                (rf"\bin thousands\b|\bin k\b|\(\s*k\s*\)|\b{_CUR} ?k\b|\bk ?{_CUR}\b|[$\u20ac\u00a3] ?k\b", 1_000),
                (r"\bin millions\b", 1_000_000))
_A_UNIT = re.compile(rf"(?i)\b(?:lakhs?|lacs?|lpa|crores?|thousands?|millions?|mio)\b|000s\b|\b1,000s?\b|'000|\(\s*k\s*\)"
                     rf"|\bin k\b|\b{_CUR} ?k\b|\bk ?{_CUR}\b|[$\u20ac\u00a3] ?k\b|\d ?k\b")
_AGAINST = re.compile(r"(?i)\b(?:not|none|except|other than|anything but|full|exact)\b|n['\u2019]t\b"
                      r"|\d ?(?:k\b|lakhs?|lacs?|crores?|thousands?|millions?)")


def _unit(question: str) -> int | None:
    """1 where the box counts in whole money, the unit where it plainly counts in one, None in any doubt."""
    traces = [found.group().lower() for found in _A_UNIT.finditer(question)]
    if not traces:
        return 1
    plain = {unit: [f.group().lower() for f in re.finditer(words, question, re.I)] for words, unit in _PLAIN_UNITS}
    said = [unit for unit, found in plain.items() if found]
    if len(said) != 1 or _AGAINST.search(question) \
            or not all(any(trace in phrase or phrase in trace for phrase in plain[said[0]]) for trace in traces):
        return None
    return said[0]


# The person's lines: at home, for jobs in other countries, and one more for a third currency.
LINES = ("salary_range", "salary_abroad_range", "salary_other_range")


def _lines(facts: dict) -> dict:
    return {name: facts[name] for name in LINES if isinstance(facts.get(name), dict)}


def named(question: str, job_country: str | None, lines: dict) -> set:
    """The currencies the form asks in; {"?"} for one that cannot be told."""
    found = {code for code, words in _WORDS.items() if re.search(words, question, re.I)}
    held = {line["currency"] for line in lines.values()}
    if re.search(_RUPEES, question, re.I) and not found & set(_RUPEE_OF.values()):
        own = held & set(_RUPEE_OF.values())
        rupee = _RUPEE_OF.get(job_country) or (next(iter(own)) if job_country is None and len(own) == 1 else None)
        found.add(rupee or "?")
    if not found and "$" in question:  # a bare dollar sign is the dollar of the job's country
        found = {_DOLLAR_OF.get(job_country) or ("USD" if job_country is None and "USD" in held else "?")}
    return found


def line_for(facts: dict, question: str, job_country: str | None, *, figure: bool, page: str = "") -> dict | None:
    """The person's line this form asks for. ``figure``: a number box, which takes no doubt at all; a text box
    says its currency and period itself."""
    lines = _lines(facts)
    home, abroad = lines.get("salary_range"), lines.get("salary_abroad_range")
    lives = facts.get("country_of_residence")
    at_home = bool(job_country and lives and job_country == lives)
    asked = named(question, job_country, lines)
    if not job_country:
        # No place known: the app chooses nothing for the person. Only a currency, named by the form or else shown by
        # the posting, that one amount of theirs is in.
        asked = asked or named(page, None, lines)
        return _only([line for line in lines.values() if line["currency"] in asked]) if len(asked) == 1 else None
    if figure and not asked:
        # A bare number is read in the money of the job's country: only a line in that currency.
        used = CURRENCY_OF.get(job_country)
        fits = [line for line in lines.values() if line["currency"] == used]
        return home if home in fits and (at_home or abroad not in fits) else abroad if abroad in fits \
            else fits[0] if fits else None
    if asked:
        fits = [line for line in lines.values() if line["currency"] in asked] if len(asked) == 1 else []
        if fits:
            return home if home in fits and (at_home or abroad not in fits) else abroad if abroad in fits else fits[0]
        if figure:
            return None  # a bare number would be read in the form's currency
    if at_home:
        return home
    return abroad or home


def _only(lines: list[dict]) -> dict | None:
    """The one amount among these; two lines that say the same are one."""
    return lines[0] if lines and len({said(line) for line in lines}) == 1 else None


def text_for(facts: dict, question: str, job_country: str | None, page: str = "") -> str | None:
    """What a text box gets: it says currency and period itself. With no job place known and two amounts that could be
    meant, both, each with what it is for: the app does not choose."""
    line = line_for(facts, question, job_country, figure=False, page=page)
    if line or job_country:
        return said(line) if line else None
    lines = _lines(facts)
    asked = named(question, None, lines) or named(page, None, lines)
    home, abroad = lines.get("salary_range"), lines.get("salary_abroad_range")
    if not asked:
        if not (home and abroad):
            line = _only(list(lines.values()))
            return said(line) if line else None
        if said(home) == said(abroad):
            return said(home)
    elif len(asked) != 1 or not (home and abroad and {home["currency"], abroad["currency"]} == asked):
        return None
    where = country_name(facts.get("country_of_residence")) if facts.get("country_of_residence") else None
    return (f"{said(home)} for a job {f'in {where}' if where else 'where I live'}; "
            f"{said(abroad)} for a job in another country")


def figure(facts: dict, choice, question: str, job_country: str | None, page: str = "") -> tuple[str, str] | None:
    """``(the one figure for a number box, what was done to it)``, or None."""
    if re.search(_NET, question, re.I):
        return None  # what was given is before tax
    line = line_for(facts, question, job_country, figure=True, page=page)
    unit = _unit(question)
    if line is None or unit is None:
        return None
    periods = {name for name, words in _PERIODS.items() if re.search(words, question, re.I)}
    if re.search(r"(?i)\blpa\b", question):
        periods.add("year")  # lakhs a year
    own = str(line.get("period", "")).lower()
    if len(periods) > 1 or periods & {"hour", "day"} or own not in ("year", "month"):
        return None
    asked = next(iter(periods), None)
    if asked is None and own != "year":
        return None  # a monthly figure read as a yearly one harms the person
    low, high = line.get("min"), line.get("max")
    ends = {"lower": low, "middle": None if low is None or high is None else (low + high) // 2, "upper": high}
    mine = line == facts.get("salary_range")
    if isinstance(choice, int) and not isinstance(choice, bool):
        value = choice if mine else None  # a figure of their own belongs to the first line's currency
    else:
        value = ends.get(str(choice)) if choice else low if re.search(r"(?i)\bminimum\b", question) else None
    if value is None:
        return None
    note = ""
    if asked is None:
        note = "the form names no period; yours is per year"
    elif asked != own:
        # Times or through twelve, inside one currency: arithmetic, and said so.
        value = value * 12 if asked == "year" else value // 12
        note = f"worked out from your amount per {own}"
    if unit == 1:
        return str(int(value)), note
    tenths = int(value) * 10 // unit
    if tenths < 10 or int(value) * 10 % unit:  # only a number people write: 3, 3.5, 60
        return None
    shown = str(tenths // 10) if tenths % 10 == 0 else f"{tenths // 10}.{tenths % 10}"
    return shown, "; ".join(filter(None, [note, f"in units of {unit:,}, as the form counts"]))


def said(line: dict) -> str:
    """A line as a text box takes it: "3,000,000 to 4,000,000 PKR per year"."""
    low, high = line.get("min"), line.get("max")
    amounts = f"{low:,}" if low == high else f"{low:,} to {high:,}"
    return f"{amounts} {line.get('currency')} per {line.get('period')}"


def missing(facts: dict, question: str, job_country: str | None) -> str:
    """Why a number box stays empty, said at the end."""
    lines = _lines(facts)
    asked = named(question, job_country, lines)
    if not job_country and lines:
        code = next(iter(asked)) if len(asked) == 1 else None
        if code and code != "?":
            if not any(line["currency"] == code for line in lines.values()):
                return f"this form asks for {code}; you gave no amount in {code}"
            if not line_for(facts, question, None, figure=True):
                return f"this page does not say where the job is, and you gave two amounts in {code}"
        return "this page does not say where the job is, and nothing says which of your amounts is meant"
    used = CURRENCY_OF.get(job_country)
    if not asked and used and not line_for(facts, question, job_country, figure=True):
        return f"this form names no currency; the job's country uses {used} and you gave no amount in {used}"
    if len(asked) == 1 and next(iter(asked)) != "?" and not line_for(facts, question, job_country, figure=True):
        return f"this form asks for {next(iter(asked))}; you gave no amount in {next(iter(asked))}"
    return "a single salary figure is for you to give"
