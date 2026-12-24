"""Several people in one private folder, fully apart (systemdesign §14).

``<root>/people.json`` lists them, ``<root>/people/<id>/`` is one person's folder, laid out as the
one-person folder was, and ``<root>/shared/`` holds only what ``shared.publish`` writes. A person is
named by a random id. A missing or unknown id is refused: there is no first or default person.

This keeps people apart in the app. It does not protect them from each other: whoever uses the same
Windows user can open every folder.
"""

import json
import os
import re
import secrets
import shutil
import sys
import time
from datetime import date
from pathlib import Path

from hireloop.app import home
from hireloop.cache import process_started

LIST, PEOPLE, SHARED = "people.json", "people", "shared"
MOVING, DELETING, LOCK = "moving.json", "deleting.json", "app.lock"
ID = re.compile(r"p-[0-9a-f]{12}")
ANSWERS = "profile.answers.json"
_LENT_BEFORE = ("|run", "|*run")  # what a released version and this one lend under: neither is carried over


class PeopleError(ValueError):
    """Said to the person as it is; it never holds a detail of theirs."""


def is_root(folder: Path) -> bool:
    """Whether this folder holds several people, or is becoming one that does."""
    return any((folder / name).exists() for name in (LIST, MOVING, DELETING, PEOPLE))


def resolve_root(chosen: str | None = None) -> Path:
    """The folder of all people. Refused like a private folder; no mark is written here, so that a
    version that knows one person only refuses it instead of starting a new profile in it."""
    folder = home.private_path(chosen)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    ours = is_root(folder) or (folder / home.MARK).exists() or (folder / "profile.json").exists()
    if not ours and any(path.name != LOCK for path in folder.iterdir()):
        raise SystemExit("That folder holds other files. Choose an empty one with --home.")
    return folder


def _write(path: Path, data) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def load(root: Path) -> list[dict]:
    path = root / LIST
    if not path.exists():
        return []
    try:
        found = json.loads(path.read_text(encoding="utf-8"))["people"]
        if all(ID.fullmatch(p["id"]) and isinstance(p["name"], str) for p in found):
            return found
    except (ValueError, KeyError, TypeError):
        pass
    raise PeopleError("The list of people is damaged. Nothing was changed.")


def folder(root: Path, ident) -> Path:
    """The folder of this person. Refused for anyone not on the list; nothing is made."""
    if not isinstance(ident, str) or not ID.fullmatch(ident) or ident not in [p["id"] for p in load(root)]:
        raise PeopleError("There is no such person.")
    found = root / PEOPLE / ident
    if not found.is_dir() or found.is_symlink() or os.path.isjunction(found):
        raise PeopleError("The folder of this person is missing.")
    return found


def _new_id() -> str:
    return "p-" + secrets.token_hex(6)


def _entry(ident: str, name: str) -> dict:
    return {"id": ident, "name": name, "added": date.today().isoformat()}


def _name(name) -> str:
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 80:
        raise PeopleError("Give a name of up to 80 characters.")
    return name.strip()


def add(root: Path, name) -> dict:
    name = _name(name)
    if needs_move(root):
        raise PeopleError("The data already here has to be moved to the first person before another is added.")
    listed = load(root)
    person = _entry(_new_id(), name)
    home.resolve(str(root / PEOPLE / person["id"]))
    (root / home.MARK).unlink(missing_ok=True)  # with it, a version for one person would use this folder
    _write(root / LIST, {"schema": 1, "people": [*listed, person]})
    return person


def left_behind(root: Path) -> bool:
    """A profile in the root beside the list: a window of the one-person version saved it after the move."""
    return (root / LIST).exists() and (root / "profile.json").exists()


def needs_move(root: Path) -> bool:
    """Data of the one-person version is here, or a move of it did not finish."""
    if (root / MOVING).exists():
        return True
    return not (root / LIST).exists() and any((root / name).exists() for name in _moved_names())


def _moved_names() -> list[str]:
    return [name for name in home.OURS if name != home.MARK]


def move(root: Path, name, share) -> str:
    """The one-person folder becomes the first person's, whole, cache included. Goes on where it stopped.

    ``share(target)`` builds ``shared/`` from the moved data. ``people.json`` is written last.
    """
    saved = root / "profile.json"
    if not saved.exists():
        saved = next(iter((root / PEOPLE).glob("p-*/profile.json")), saved)
    if saved.exists() and os.environ.get("CLAUDECODE") \
            and json.loads(saved.read_text(encoding="utf-8")).get("fictional") is not True:
        raise PeopleError("A real person's details are not used inside an AI coding session.")
    record = root / MOVING
    if record.exists():
        person = json.loads(record.read_text(encoding="utf-8"))
    else:
        person = _entry(_new_id(), _name(name))
        _write(record, person)
    # First: a folder with this mark and no profile is, to a version for one person, a new one of its own.
    (root / home.MARK).unlink(missing_ok=True)
    ident = person["id"]
    if any(p["id"] == ident for p in load(root)):  # stopped between the list and the last tidying
        _finish_move(root)
        return ident
    target = root / PEOPLE / ident
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    for item in _moved_names():
        source = root / item
        if not source.exists():
            continue
        if (target / item).exists():
            raise PeopleError(f"“{item}” is both in {root} and in {target}. Nothing is lost and nothing more was "
                              f"moved. Put the one you do not want somewhere else and start hireloop again.")
        try:
            os.replace(source, target / item)
        except OSError:
            raise PeopleError("A file is in use. Close the other program and start hireloop again.") from None
    (target / home.MARK).write_text("hireloop private folder\n", encoding="utf-8")
    _give_id(target, ident)
    try:
        share(target)
    except Exception as failure:  # sharing is a saving; the person's data is moved either way
        print(f"hireloop: nothing shared from the moved data ({type(failure).__name__})", file=sys.stderr)
    _write(root / LIST, {"schema": 1, "people": [*load(root), person]})
    _finish_move(root)
    return ident


def _finish_move(root: Path) -> None:
    (root / home.MARK).unlink(missing_ok=True)
    (root / MOVING).unlink(missing_ok=True)


def _give_id(target: Path, ident: str) -> None:
    profile = home.load_profile(target)
    if profile is not None:
        profile["id"] = ident
        for part in ("answer_book", "agreed"):
            profile[part] = {k: v for k, v in profile.get(part, {}).items() if not k.endswith(_LENT_BEFORE)}
        if (target / "cv.pdf").is_file():
            profile.setdefault("facts", {})["resume"] = str(target / "cv.pdf")
        home.save_profile(target, profile)
    answers = target / ANSWERS
    if answers.exists():
        data = json.loads(answers.read_text(encoding="utf-8"))
        _write(answers, data | {"profile_id": ident})


def delete(root: Path, ident) -> None:
    """This person's whole folder and their line in the list. ``shared/`` holds nothing of theirs."""
    folder(root, ident)
    _write(root / DELETING, {"id": ident})
    finish_delete(root)


def finish_delete(root: Path) -> None:
    """Carry out a delete that was asked for, also one that was interrupted."""
    record = root / DELETING
    if not record.exists():
        return
    ident = json.loads(record.read_text(encoding="utf-8"))["id"]
    if not ID.fullmatch(ident):
        raise PeopleError("The record of a deletion is damaged. Nothing was deleted.")
    target = root / PEOPLE / ident
    if target.exists():
        if target.is_symlink() or os.path.isjunction(target):
            raise PeopleError("The folder of this person is a link. Nothing was deleted.")
        shutil.rmtree(target)
    _write(root / LIST, {"schema": 1, "people": [p for p in load(root) if p["id"] != ident]})
    record.unlink()


def take(root: Path) -> Path:
    """One app at a time for one root. Returns the lock, which ``release`` removes."""
    lock = root / LOCK
    for _ in range(3):
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError):
            if _held(lock):
                break
            try:
                os.replace(lock, lock.with_name(f"{LOCK}.left.{os.getpid()}"))  # only one of two gets it
                lock.with_name(f"{LOCK}.left.{os.getpid()}").unlink()
            except OSError:
                pass
            continue
        try:
            os.write(handle, json.dumps({"pid": os.getpid(), "started": process_started(os.getpid())}).encode())
        finally:
            os.close(handle)
        return lock
    raise PeopleError("hireloop is already open for this folder. Use that window, or close it first.")


def _held(lock: Path) -> bool:
    """A live owner holds its lock however long it runs; one not yet written is held for a minute."""
    try:
        owner = json.loads(lock.read_text(encoding="utf-8"))
        return process_started(int(owner["pid"])) == owner["started"]
    except (OSError, ValueError, KeyError, TypeError):
        try:
            return time.time() - lock.stat().st_mtime < 60
        except OSError:
            return False


def release(lock: Path) -> None:
    lock.unlink(missing_ok=True)
