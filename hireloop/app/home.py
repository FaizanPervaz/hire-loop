"""The private folder: a person's profile, CV, learned knowledge, logs and pictures."""

import json
import os
import re
import shutil
from pathlib import Path

from hireloop import countries, fields, salary
from hireloop.profile import LENT
from hireloop.app import valid


MARK = ".hireloop"
# Everything the app and its runs make. Nothing else is ever deleted.
OURS = (MARK, "profile.json", "profile.json.tmp", "profile.answers.json",
        "profile.answers.json.tmp", "cv.pdf", "cv.lines.json", "cv.lines.json.tmp", "worked.json", "worked.json.tmp", "hireloop.db", "hireloop.db-journal", "last-run.txt", "out",
        "cache", "runs", "cv-runs", "pages", "structures")


def private_path(chosen: str | None = None) -> Path:
    """Where the private folder is. Refused inside a git working tree or OneDrive; nothing is made."""
    if chosen:
        folder = Path(chosen)
    elif os.name == "nt":
        folder = Path(os.environ["LOCALAPPDATA"]) / "hireloop"
    else:
        folder = Path.home() / ".local" / "share" / "hireloop"
    folder = folder.resolve()
    if any("onedrive" in part.lower() for part in folder.parts):
        raise SystemExit("The private folder may not be under OneDrive. Choose another with --home.")
    if any((above / ".git").exists() for above in (folder, *folder.parents)):
        raise SystemExit("The private folder may not be inside a git folder. Choose another with --home.")
    return folder


def resolve(chosen: str | None = None) -> Path:
    """Create and return the folder of one person."""
    folder = private_path(chosen)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    mark = folder / MARK
    if not mark.exists():
        # A folder called "runs" or "cache" may be anybody's: only our own profile says the folder is ours.
        if any(folder.iterdir()) and not (folder / "profile.json").exists():
            raise SystemExit("That folder holds other files. Choose an empty one with --home.")
        mark.write_text("hireloop private folder\n", encoding="utf-8")
    return folder


# Sentences that changed what they ask: an answer to the old wording does not count and is asked once more.
ASKED_AGAIN = ("facts.cv_is_complete", "facts.prior_employers_complete", "facts.interviewed_companies_complete",
               "facts.relative_companies_complete", "facts.noncompete", "facts.sanctioned_country",
               "consents.truth_certification")
SAID = 2  # which wording an answer was given to


def load_profile(folder: Path) -> dict | None:
    path = folder / "profile.json"
    if not path.exists():
        return None
    profile = json.loads(path.read_text(encoding="utf-8"))
    stale = [(group, name) for group, name in (each.split(".") for each in ASKED_AGAIN)
             if name in profile.get(group, {}) and profile.get("origin", {}).get(f"{group}.{name}", {}).get("said") != SAID]
    for group, name in stale:  # written at once: a run reads the file itself
        del profile[group][name]
        profile.setdefault("origin", {})[f"{group}.{name}"] = {"from": "asked again"}
    if stale:
        save_profile(folder, profile)
    return profile


# A list the CV can change, and the statements that were made about it.
_ABOUT_THE_CV = {"facts.prior_employers": ("cv_is_complete", "prior_employers_complete"), "skills": ("cv_is_complete",)}


def take_back(profile: dict, names) -> None:
    """A statement made about another CV does not count: asked once more."""
    for name in names:
        if profile.get("facts", {}).pop(name, None) is not None:
            profile.setdefault("origin", {})[f"facts.{name}"] = {"from": "cv changed"}


def cv_changed(folder: Path) -> None:
    if profile := load_profile(folder):
        take_back(profile, ("cv_is_complete", "prior_employers_complete"))
        save_profile(folder, profile)


def new_profile(test_person: bool, ident: str = "me") -> dict:
    return {"schema": 1, "id": ident, "fictional": test_person, "facts": {}, "work_status": {}, "consents": {},
            "answer_book": {}, "skills": [], "origin": {}}


def save_profile(folder: Path, profile: dict) -> None:
    temporary = folder / "profile.json.tmp"
    temporary.write_text(json.dumps(profile, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, folder / "profile.json")


# Lists whose entries never hold a comma, so that several on one line work like one per line. Not places, companies,
# pronouns or where one heard: a comma or a slash is part of those.
_SEVERAL = {"facts.languages": r"[,;/](?![^()]*\))", "facts.job_kinds": r"[,;](?![^()]*\))"}
_EXAMPLES = {"facts.email": ("an e-mail address", "name@example.com"),
             "facts.phone": ("a phone number, with its country code if you can", "+1 415 555 0132"),
             "facts.linkedin": ("the address of your page", "https://www.linkedin.com/in/alex-example"),
             "facts.github": ("the address of your page", "https://github.com/alex-example"),
             "facts.website": ("a web address", "https://alex.example.com"),
             "facts.country_of_residence": ("a country: its name, a nationality or its two letters", "Pakistan")}


# What may stand behind a number: the unit the field itself counts in, nothing else.
_UNITS = {"facts.years_experience": r"years?|yrs?", "facts.onsite_days_per_week_max": r"days?(?:\s*(?:a|per|/)\s*week)?"}


def _digits(path: str, value) -> str:
    """"5 years" for a count of years is 5; a final dot says nothing. Anything else is left as typed."""
    unit = _UNITS.get(path)
    found = re.fullmatch(rf"\s*(\d+)\s*(?:(?i:{unit}))?\.?\s*" if unit else r"\s*(\d+)\s*\.?\s*", str(value))
    return found[1] if found else str(value)


def wanted(path: str, value) -> str:
    """What a refused field needs, with an example that is taken. Never what was typed."""
    entry = entry_for(path)
    control = entry.control
    meant = valid.two_countries(value) if path in ("facts.citizenship", "facts.country_of_residence") else []
    if meant:
        names = [countries.country_name(code) for code in meant]
        what, example = f"one country, and that nationality fits {' or '.join(names)}. Write the country's name", names[0]
    elif path in _EXAMPLES:
        what, example = _EXAMPLES[path]
    elif path.endswith("_year"):
        what, example = "a year from 1950 to 2040, in four digits", "2021"
    elif control == "countries":
        what, example = "countries or nationalities, one per line or with commas between them", "Pakistani, British"
    elif control == "number":
        what, example = "a whole number below 10000, in digits", "5"
    elif control == "yes_no":
        what, example = "Yes or No", "Yes"
    elif entry.choices:
        what, example = f"one of: {', '.join(entry.choices)}", entry.choices[0]
    elif control == "slider_range":
        what, example = "a lowest and a highest amount, a currency and year or month", "40000 to 60000 USD per year"
        chosen = str(value.get("currency", "")) if isinstance(value, dict) else ""
        signs = [_signed(value.get(end, ""))[1] for end in ("min", "max")] if chosen else []
        if isinstance(value, dict) and (not chosen or value.get("period") not in ("year", "month")):
            what = "a currency and year or month with the amounts. Choose the currency and per year or per month"
        if any(sign and chosen not in _SIGNS[sign] for sign in signs):
            what = f"amounts in the currency chosen: you chose {chosen}, and an amount names another"
    elif path == "skills":
        what, example = "one skill per line, with its years in digits after a colon if you give them", "Python: 5"
    elif control == "list":
        what, example = "one entry per line, up to 200 characters each", "Example"
    else:
        what = f"text of up to {10000 if control == 'long_text' else 500} characters"
        example = "Alex Example"
    said = entry.label.replace("{country}", "that country").replace(": {list}", " listed")
    return f"“{said}” needs {what}. For example: {example}"


class Refused(ValueError):
    """A change that does not fit its field. Names the field, never the value."""

    def __init__(self, path: str, why: str):
        super().__init__(why)
        self.path = path


def entry_for(path: str):
    parts = path.split(".")
    if parts[0] == "work_status" and len(parts) == 3 and parts[1] in valid.CODES:
        path = f"work_status.{{country}}.{parts[2]}"
    return fields.by_path().get(path)


def _text(value, limit) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= limit


def check(path: str, value):
    """The value as it is stored, or Refused."""
    entry = entry_for(path)
    if entry is None:
        raise Refused(path, "There is no such field.")
    if path == "facts.resume":  # set by uploading the file, never by a text
        raise Refused(path, f"“{entry.label}” is not typed. Upload the PDF on the first screen.")
    control = entry.control
    if path == "skills" and isinstance(value, list):
        lines = [_skill_lines(item) if isinstance(item, str) else [item] for item in value]
        if None in lines or value and not any(lines):
            raise Refused(path, wanted(path, value))
        value = [skill for line in lines for skill in line]
    if path in _SEVERAL and isinstance(value, list):
        value = _split(path, value)
    if path == "facts.salary_single" and str(value).isdecimal() and 0 < int(value) < 10 ** 9:
        return int(value)  # "another number"
    if path == "skills":
        if isinstance(value, list) and len(value) <= 200:
            given = [{"name": s} if isinstance(s, str) else s for s in value]  # a CV names skills without years
            if all(isinstance(s, dict) and _text(s.get("name"), 80)
                   and (s.get("years") is None or isinstance(s["years"], int) and 0 <= s["years"] <= 80)
                   for s in given):
                return [{"name": s["name"].strip(), "aliases": [], "years": s.get("years")} for s in given]
    elif control == "yes_no":
        if isinstance(value, bool):
            return value
    elif control == "number":
        value = _digits(path, value)
        if value.isdecimal() and int(value) < 10000:
            return str(int(value))
    elif control in ("many_of", "list", "countries"):
        if isinstance(value, list) and 0 < len(value) <= 100 and all(_text(v, 200) for v in value) \
                and (not entry.choices or all(v in entry.choices for v in value)):
            return [v.strip() for v in value]
    elif control == "slider_range":
        if isinstance(value, dict) and _text(value.get("currency"), 8) and value.get("period") in ("year", "month"):
            low, high = (value.get(k) if value.get(k) not in ("", None) else None for k in ("min", "max"))
            code = value["currency"]
            low, high = _amount(high if low is None else low, code), _amount(low if high is None else high, code)
            if low is not None and high is not None and low <= high:  # one amount alone is both ends
                return {"min": low, "max": high, "currency": value["currency"], "period": value["period"]}
    elif control == "one_of" and entry.choices:
        if value in entry.choices:
            return value
    elif _text(value, 10000 if control == "long_text" else 500):
        return value.strip()
    raise Refused(path, wanted(path, value))


def _split(path: str, value: list) -> list:
    found = []
    for item in value:
        found += [p.strip() for p in re.split(_SEVERAL[path], item) if p.strip()] or [item] \
            if isinstance(item, str) else [item]
    return found


def _skill_lines(line: str) -> list[dict] | None:
    """The skills of one typed line, "name" or "name: years". None when what stands as years is no number of years:
    nothing typed is dropped. A colon between two digits ("1:2") belongs to the name."""
    found = []
    for part in re.split(r"[,;](?![^()]*\))", line):
        colons = [at.start() for at in re.finditer(r"(?<!\d):|:(?!\d)", part)]
        name, tail = (part[: colons[-1]], part[colons[-1] + 1 :]) if colons else (part, "")
        years = re.fullmatch(r"\s*(\d{1,2})\s*(?i:years?|yrs?)?\.?\s*", tail)
        if tail.strip() and not (years and int(years[1]) <= 80):
            return None
        if name.strip():
            found.append({"name": name.strip(), "years": int(years[1]) if years else None})
    return found


_SCALES = {"": 1, "k": 10 ** 3, "thousand": 10 ** 3, "m": 10 ** 6, "million": 10 ** 6, "lakh": 10 ** 5,
           "lakhs": 10 ** 5, "lac": 10 ** 5, "lacs": 10 ** 5, "crore": 10 ** 7, "cr": 10 ** 7}


# A code or sign typed with an amount, and the currencies it may stand for. app.js has the same rule.
_SIGNS = {"$": ("USD", "CAD", "AUD", "SGD"), "€": ("EUR",), "£": ("GBP",), "₹": ("INR",),
          "rs": ("PKR", "INR", "NPR", "LKR")}
_SIGNS |= {code.lower(): (code,) for code in salary.CODES}
_SIGN = "|".join(re.escape(sign) for sign in sorted(_SIGNS, key=len, reverse=True))


def _signed(value) -> tuple[str, str]:
    """``(the amount, the code or sign typed before or behind it)``."""
    text = str(value).strip().lower()
    for pattern in (rf"(?P<sign>{_SIGN})\.?\s*(?P<rest>\d.*)", rf"(?P<rest>\d.*?)\s*(?P<sign>{_SIGN})\.?"):
        if found := re.fullmatch(pattern, text):
            return found["rest"], found["sign"]
    return text, ""


def _amount(value, currency: str) -> int | None:
    """An amount of money as people write it: "150k", "1,5 lakh", "PKR 1,500,000". None when it could be misread."""
    if isinstance(value, bool):
        return None
    text, sign = _signed(value)
    if sign and currency not in _SIGNS[sign]:
        return None
    found = re.fullmatch(r"(\d[\d, ]*?)(?:\.(\d+))?\s*([a-z]*)", text)
    if not found or found[3] not in _SCALES:
        return None
    whole, part, scale = found[1], found[2], _SCALES[found[3]]
    if found[3]:  # before "k" or "lakh" a comma is the decimal sign, with one or two digits after it
        if "," in whole or " " in whole:
            comma = re.fullmatch(r"(\d+),(\d{1,2})", whole)
            if part is not None or not comma:
                return None
            whole, part = comma[1], comma[2]
    elif len(part or "") == 3 or not re.fullmatch(r"\d+|\d{1,3}(?:[, ]\d{2,3})*[, ]\d{3}", whole):
        return None  # "150.000", "1,50"
    number = float(re.sub(r"[, ]", "", whole) + "." + (part or "0")) * scale
    return round(number) if abs(number - round(number)) < 1e-6 and number < 10 ** 11 else None


def apply_valid(profile: dict, changes: dict) -> tuple[dict, dict]:
    """``apply`` for every change that can be stored; the others come back as path -> what is wrong."""
    kept, refused = dict(changes), {}
    if changes and all(entry_for(path) is None for path in changes):
        apply(profile, changes)  # nothing here is a field at all: that is an error, not something typed
    while True:
        try:
            return apply(profile, kept), refused
        except Refused as error:
            refused[error.path] = str(error)
            del kept[error.path]


def apply(profile: dict, changes: dict, origin: str = "you") -> dict:
    """A changed copy of the profile; all changes or none. None means not answered."""
    updated = json.loads(json.dumps(profile))
    checked = {}
    for path, value in changes.items():
        if value is not None:
            kept = check(path, value)
            value = valid.fixed(path, kept)
            if value is None:
                raise Refused(path, wanted(path, kept))
        elif entry_for(path) is None:
            raise Refused(path, "There is no such field.")
        checked[path] = value
    for path, value in checked.items():
        if entry_for(path) is None:
            raise Refused(path, "There is no such field.")
        *above, last = path.split(".")
        node = updated
        for name in above:
            node = node.setdefault(name, {})
        if value is None:
            node.pop(last, None)
            updated["origin"].pop(path, None)
        elif node.get(last) != value:
            node[last] = value
            updated["origin"][path] = {"from": origin} | ({"said": SAID} if path in ASKED_AGAIN else {})
            if origin == "cv":
                take_back(updated, _ABOUT_THE_CV.get(path, ()))
    return updated


def values(profile: dict) -> dict:
    """``{path: value}`` of everything answered."""
    found = {f"{group}.{name}": value for group in ("facts", "consents")
             for name, value in profile.get(group, {}).items()}
    for country, status in profile.get("work_status", {}).items():
        found |= {f"work_status.{country}.{name}": value for name, value in status.items()}
    if profile.get("skills"):
        found["skills"] = profile["skills"]
    return {path: value for path, value in found.items() if entry_for(path)}


def missing(profile: dict) -> list[str]:
    """The paths not answered yet, which the screen asks for."""
    have = values(profile)
    countries = list(profile.get("work_status", {})) or ["US"]
    wanted = []
    for entry in fields.ENTRIES:
        if entry.group == "voluntary" and entry.path != "facts.decline_voluntary":
            continue
        if "{country}" in entry.path:
            wanted += [entry.path.replace("{country}", country) for country in countries]
        elif entry.path != "facts.resume":
            wanted.append(entry.path)
    # A company list the person confirmed complete is answered, also when it is empty.
    if have.get("facts.current_role") is True:  # a job still held has no end
        wanted = [path for path in wanted if not path.startswith("facts.current_end_")]
    return [path for path in wanted if path not in have and have.get(f"{path}_complete") is not True]


# The profile values a suggestion is picked from.
_PICKED_FROM = ("facts.street", "facts.city", "facts.state", "facts.postal_code", "facts.country_of_residence",
                "facts.current_location", "facts.work_location", "facts.school", "facts.degree",
                "facts.field_of_study", "facts.current_company")
PICK = "a picked suggestion"


def basis(profile: dict, path: str):
    """What a lent value came from: one field, or for a pick every value it may have been picked for."""
    have = values(profile)
    return [have.get(p) for p in _PICKED_FROM] if path == PICK else have.get(path)


def forget_lent(folder: Path) -> None:
    """Take out of the saved profile anything that was only ever lent to one run."""
    profile = load_profile(folder)
    if not profile:
        return
    changed = False
    for part in ("answer_book", "agreed"):
        # The old mark stood alone after the question; a company's key has its host before the name, "Run" too.
        kept = {k: v for k, v in profile.get(part, {}).items()
                if not (k.endswith("|" + LENT) or k.endswith("|run") and k.count("|") == 1)}
        changed = changed or kept != profile.get(part, {})
        profile[part] = kept
    if profile.pop("once", None) is not None or changed:
        save_profile(folder, profile)


def use_cv(folder: Path) -> None:
    """A saved profile names the CV that is in the folder, however and whenever it got there."""
    cv, profile = folder / "cv.pdf", load_profile(folder)
    if profile and cv.is_file() and profile["facts"].get("resume") != str(cv):
        profile["facts"]["resume"] = str(cv)
        save_profile(folder, profile)


def delete_everything(folder: Path) -> None:
    """Delete what the app made, by name. Other files and the folder itself stay."""
    for name in OURS:
        child = folder / name
        if name == MARK or not child.exists():
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
