"""The private folder: a person's profile, CV, learned knowledge, logs and pictures."""

import json
import os
import re
import shutil
from pathlib import Path

from hireloop import countries, fields
from hireloop.app import valid


MARK = ".hireloop"
# Everything the app and its runs make. Nothing else is ever deleted.
OURS = (MARK, "profile.json", "profile.json.tmp", "profile.answers.json",
        "profile.answers.json.tmp", "cv.pdf", "hireloop.db", "hireloop.db-journal", "last-run.txt",
        "cache", "runs", "cv-runs", "pages", "structures")


def resolve(chosen: str | None = None) -> Path:
    """Create and return the folder. Refused inside a git working tree or OneDrive."""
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
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    mark = folder / MARK
    if not mark.exists():
        # A folder called "runs" or "cache" may be anybody's: only our own profile says the folder is ours.
        if any(folder.iterdir()) and not (folder / "profile.json").exists():
            raise SystemExit("That folder holds other files. Choose an empty one with --home.")
        mark.write_text("hireloop private folder\n", encoding="utf-8")
    return folder


def load_profile(folder: Path) -> dict | None:
    path = folder / "profile.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def new_profile(test_person: bool) -> dict:
    return {"schema": 1, "id": "me", "fictional": test_person, "facts": {}, "work_status": {}, "consents": {},
            "answer_book": {}, "skills": [], "origin": {}}


def save_profile(folder: Path, profile: dict) -> None:
    temporary = folder / "profile.json.tmp"
    temporary.write_text(json.dumps(profile, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, folder / "profile.json")


# Lists whose entries never hold a comma, so that several on one line work like one per line. Not places, companies,
# pronouns or where one heard: a comma or a slash is part of those.
_SEVERAL = {"skills": r"[,;](?![^()]*\))", "facts.languages": r"[,;/](?![^()]*\))", "facts.job_kinds": r"[,;](?![^()]*\))"}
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
    elif control == "list":
        what, example = "one entry per line, up to 200 characters each", "Python" if path == "skills" else "Example"
    else:
        what = f"text of up to {10000 if control == 'long_text' else 500} characters"
        example = "Alex Example"
    return f"“{entry.label}” needs {what}. For example: {example}"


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
    control = entry.control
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
        if isinstance(value, dict) and all(isinstance(value.get(k), int) for k in ("min", "max")) \
                and 0 <= value["min"] <= value["max"] and _text(value.get("currency"), 8) \
                and value.get("period") in ("year", "month"):
            return {k: value[k] for k in ("min", "max", "currency", "period")}
    elif control == "one_of" and entry.choices:
        if value in entry.choices:
            return value
    elif _text(value, 10000 if control == "long_text" else 500):
        return value.strip()
    raise Refused(path, wanted(path, value))


def _split(path: str, value: list) -> list:
    found = []
    for item in value:
        given = item if isinstance(item, dict) else {"name": item}
        parts = [p.strip() for p in re.split(_SEVERAL[path], str(given.get("name", ""))) if p.strip()]
        if isinstance(item, dict):  # a skill with its years: several names on one line share none
            found += [item] if len(parts) < 2 else [{"name": part, "years": None} for part in parts]
        else:
            found += parts or [item]
    return found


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
            updated["origin"][path] = {"from": origin}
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
        elif entry.path not in ("facts.resume", "facts.new_questions"):  # the last is a setting with a default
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
