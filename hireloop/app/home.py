"""The private folder: a person's profile, CV, learned knowledge, logs and pictures."""

import json
import os
import shutil
from pathlib import Path

from hireloop import fields
from hireloop.profile import LENT
from hireloop.app import valid


MARK = ".hireloop"
# Everything the app and its runs make. Nothing else is ever deleted.
OURS = (MARK, "profile.json", "profile.json.tmp", "profile.answers.json",
        "profile.answers.json.tmp", "cv.pdf", "hireloop.db", "hireloop.db-journal", "last-run.txt", "out",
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


def load_profile(folder: Path) -> dict | None:
    path = folder / "profile.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def new_profile(test_person: bool, ident: str = "me") -> dict:
    return {"schema": 1, "id": ident, "fictional": test_person, "facts": {}, "work_status": {}, "consents": {},
            "answer_book": {}, "skills": [], "origin": {}}


def save_profile(folder: Path, profile: dict) -> None:
    temporary = folder / "profile.json.tmp"
    temporary.write_text(json.dumps(profile, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, folder / "profile.json")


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
        if str(value).isdecimal() and int(value) < 10000:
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
    raise Refused(path, f"That does not fit “{entry.label}”.")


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
                raise Refused(path, f"That is not a valid value for “{entry_for(path).label}”.")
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
