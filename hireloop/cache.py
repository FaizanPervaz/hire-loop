"""What the agent learned, as versioned snapshots (systemdesign §5). No field holds an applicant's value."""

import copy
import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from hireloop.text import normalise
from hireloop.types import Field, Meaning

SCHEMA = 1
LOCK_WAIT_S = 10.0
_LEVELS = ("site_types", "companies", "jobs", "questions")
_LEARNERS = ("rule", "ai", "person")
_MEANING = ("meaning", "country", "when", "polarity", "employer")


class CacheError(ValueError):
    """Something that may not be saved, or a file that may not be used."""


@dataclass(frozen=True)
class Entry:
    """What one wording means. The caller still runs the do-not-reuse guard on it."""

    meaning: Meaning
    options: dict
    learned_by: str


# --- the closed schema -----------------------------------------------------
# A spec is: a type, a function that accepts or refuses, [spec] for a list,
# {str: spec} for a mapping with free keys, or {name: spec} for a closed object.

def _check(value, spec, where: str) -> None:
    if isinstance(spec, list):
        _expect(isinstance(value, list), where)
        for item in value:
            _check(item, spec[0], where)
    elif isinstance(spec, dict) and str in spec:
        _expect(isinstance(value, dict), where)
        for key, item in value.items():
            _check(item, spec[str], f"{where}.{key}")
    elif isinstance(spec, dict):
        _expect(isinstance(value, dict) and value.keys() <= spec.keys(), where)
        for key, item in value.items():
            _check(item, spec[key], f"{where}.{key}")
    elif isinstance(spec, type):
        _expect(isinstance(value, spec), where)
    else:
        _expect(spec(value), where)


def _expect(ok: bool, where: str) -> None:
    if not ok:
        # The place only: the refused content could be a value.
        raise CacheError(f"not allowed in the cache at {where}")


def _text_or_none(value) -> bool:
    return value is None or isinstance(value, str)


def _address(value) -> bool:
    """A URL or host with no query beyond {company} and {job_id}, and no user info or fragment."""
    if value is None:
        return True
    if not isinstance(value, str):
        return False
    parts = urlsplit(value if "//" in value else f"//{value}")
    query = re.sub(r"[\w-]+=\{(?:company|job_id)\}&?", "", parts.query)
    return not query and not parts.fragment and "@" not in parts.netloc


_LOCATOR = {"by": str, "value": str, "name": _text_or_none}
_POLICY = {str: {"method": str, "reason": str}}
_A_MEANING = {name: _text_or_none for name in _MEANING}
_SITE = {
    "recognise": {"hosts": [_address], "markers": [_LOCATOR]}, "form_url": _address,
    "pages": [{"id": str, "marker": lambda v: v is None or _check(v, _LOCATOR, "marker") is None,
               "next": lambda v: v is None or _check(v, _LOCATOR, "next") is None}],
    "submit": [_LOCATOR], "standard": {str: _A_MEANING}, "ignore": [_LOCATOR], "policy": _POLICY,
}
_COMPANY = {"name": str, "hosts": [_address], "form_url": _address, "locators": {str: [_LOCATOR]}, "policy": _POLICY}
_JOB = {"form_fingerprint": str, "field_keys": [str]}
_QUESTION = {"context": _text_or_none, "options_fingerprint": _text_or_none, "meaning": _A_MEANING,
             "options": {str: str}, "learned_by": lambda v: v in _LEARNERS}


def _canonical_ok(label: str, canonical: str) -> bool:
    """yes, no, decline, a country code, or the option's own wording: never anything else."""
    return canonical in ("yes", "no", "decline", label) or bool(re.fullmatch(r"[A-Z]{2}", canonical))


def _validate(data) -> None:
    top = {"schema": int, "version": int, "parent": int, "created": str, "created_by_run": str,
           "site_types": {str: _SITE}, "companies": {str: _COMPANY}, "jobs": {str: _JOB},
           "questions": {str: [_QUESTION]}}
    _expect(isinstance(data, dict) and data.keys() == top.keys() and data["schema"] == SCHEMA, "top")
    _check(data, top, "cache")
    for entries in data["questions"].values():
        for entry in entries:
            _expect(entry.keys() == _QUESTION.keys() and entry["meaning"].keys() == _A_MEANING.keys(), "question")
            _expect(all(_canonical_ok(k, v) for k, v in entry["options"].items()), "options")


def _empty() -> dict:
    return {level: {} for level in _LEVELS}


def _current(directory: Path) -> int:
    path = directory / "CURRENT"
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8").strip()
    _expect(text.isdigit(), "CURRENT")
    return int(text)


def _read(directory: Path, version: int) -> dict:
    data = json.loads((directory / "versions" / f"{version}.json").read_text(encoding="utf-8"))
    _validate(data)
    return data


def _load_data(directory: Path) -> tuple[int, dict, str | None]:
    """The current version, its data and, if it was refused, why. A refused cache is empty."""
    try:
        version = _current(directory)
        return (version, _read(directory, version), None) if version else (0, _empty(), None)
    except (OSError, ValueError, TypeError, AttributeError) as error:
        return 0, _empty(), type(error).__name__


def _options_fingerprint(field: Field) -> str:
    labels = sorted(normalise(o.label, "") for o in field.options)
    return "sha256:" + hashlib.sha256(json.dumps(labels).encode()).hexdigest()


class Snapshot:
    """One run's view: the version loaded at the start, plus what this run has learned."""

    def __init__(self, directory: Path, version: int, data: dict):
        self.directory, self.version = directory, version
        self._data = data
        self._learned: list[tuple] = []

    # lookup: job, company, site type, question

    def job(self, key: str) -> dict | None:
        """The remembered shape of one job's form."""
        return copy.deepcopy(self._data["jobs"].get(key))

    def company(self, key: str) -> dict | None:
        """What differs at one company, keyed `<site>/<company>`."""
        return copy.deepcopy(self._data["companies"].get(key))

    def site(self, name: str) -> dict | None:
        """The recipe for a site type."""
        return copy.deepcopy(self._data["site_types"].get(name))

    def standard(self, site: str, names: list[str]) -> Meaning | None:
        """The meaning of a standard control, found by its `name` or `id`."""
        standard = self._data["site_types"].get(site, {}).get("standard", {})
        return next((Meaning(**standard[n]) for n in names if n in standard), None)

    def method(self, site: str, company: str, step: str) -> str | None:
        """The method for a step: the company's choice, else the site type's."""
        for level in (self._data["companies"].get(f"{site}/{company}"), self._data["site_types"].get(site)):
            if level and step in level.get("policy", {}):
                return level["policy"][step]["method"]
        return None

    def locators(self, site: str, company: str, field_key: str) -> list | None:
        """A company's replacement locators for a field, if it has any."""
        found = self._data["companies"].get(f"{site}/{company}", {}).get("locators", {}).get(field_key)
        return copy.deepcopy(found)

    def question(self, field: Field) -> Entry | None:
        """What this wording meant before: same context, and same options where they mattered."""
        fingerprint = _options_fingerprint(field)
        matches = [e for e in self._data["questions"].get(field.key, [])
                   if e["context"] == field.context and e["options_fingerprint"] in (None, fingerprint)]
        if not matches:
            return None
        best = max(matches, key=lambda e: e["options_fingerprint"] is not None)
        return Entry(Meaning(**best["meaning"]), dict(best["options"]), best["learned_by"])

    # learning: only after the step passed its readback

    def learn_site(self, name: str, recipe: dict) -> None:
        """Remember parts of a site type's recipe."""
        _check(recipe, _SITE, "site_types")
        self._learned.append(("site_types", name, copy.deepcopy(recipe)))

    def learn_company(self, key: str, parts: dict) -> None:
        """Remember what differs at one company."""
        _check(parts, _COMPANY, "companies")
        self._learned.append(("companies", key, copy.deepcopy(parts)))

    def learn_job(self, key: str, form_fingerprint: str, field_keys: list[str]) -> None:
        """Remember the shape of one job's form."""
        job = {"form_fingerprint": form_fingerprint, "field_keys": list(field_keys)}
        _check(job, _JOB, "jobs")
        self._learned.append(("jobs", key, job))

    def learn_question(self, field: Field, meaning: Meaning, options: dict, learned_by: str, *,
                       options_settle: bool = False) -> None:
        """Remember a wording. `options` covers every offered option, so no pick can be told from it."""
        _expect(meaning.meaning != "unknown", "meaning")
        offered = {normalise(o.label, "") for o in field.options}
        _expect(set(options) == offered or (not field.options_complete and not options), "options")
        entry = {"context": field.context,
                 "options_fingerprint": _options_fingerprint(field) if options_settle else None,
                 "meaning": asdict(meaning), "options": dict(options), "learned_by": learned_by}
        _check(entry, _QUESTION, "questions")
        _expect(all(_canonical_ok(k, v) for k, v in options.items()), "options")
        self._learned.append(("questions", field.key, entry))

    # saving

    def save(self, run_id: str, log) -> int | None:
        """Add this run's learning on top of CURRENT. Returns the new version, or None if none was written."""
        if not self._learned:
            return None
        self.directory.mkdir(parents=True, exist_ok=True)
        lock = self.directory / ".lock"
        deadline = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except (FileExistsError, PermissionError):
                if time.monotonic() >= deadline:
                    log.write("error", kind="cache_lock", message="cache not saved: lock held")
                    return None
                time.sleep(0.05)
        try:
            return self._write(run_id, log)
        finally:
            lock.unlink(missing_ok=True)

    def _write(self, run_id: str, log) -> int | None:
        parent, stored, refused = _load_data(self.directory)
        data = {level: copy.deepcopy(stored[level]) for level in _LEVELS}
        clashes = []
        for level, key, learned in self._learned:
            if level == "questions":
                self._merge_question(data, key, learned, clashes)
            elif level == "jobs":
                data[level][key] = learned
            else:
                known = data[level].setdefault(key, {})
                for part, value in learned.items():
                    if isinstance(value, dict) and isinstance(known.get(part), dict):
                        known[part] = known[part] | value
                    else:
                        known[part] = value
        if not refused and not clashes and all(data[level] == stored[level] for level in _LEVELS):
            return None
        versions = self.directory / "versions"
        versions.mkdir(exist_ok=True)
        version = 1 + max((int(p.stem) for p in versions.glob("*.json") if p.stem.isdigit()), default=0)
        created = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        data = {"schema": SCHEMA, "version": version, "parent": parent, "created": created,
                "created_by_run": run_id} | data
        _validate(data)
        for path, text in ((versions / f"{version}.json", json.dumps(data, indent=1, ensure_ascii=False)),
                           (self.directory / "CURRENT", str(version))):
            temporary = path.with_name(path.name + ".tmp")
            temporary.write_text(text, encoding="utf-8", newline="\n")
            os.replace(temporary, path)
        log.write("cache_saved", version=version, parent=parent, clashes=clashes)
        return version

    def _merge_question(self, data: dict, key: str, learned: dict, clashes: list) -> None:
        def same_slot(entry):
            return (entry["context"], entry["options_fingerprint"]) == (
                learned["context"], learned["options_fingerprint"])

        entries = data["questions"].get(key, [])
        there = next((e for e in entries if same_slot(e)), None)
        seen = next((e for e in self._data["questions"].get(key, []) if same_slot(e)), None)
        others = [e for e in entries if not same_slot(e)]
        if key in clashes:
            return
        if there and there["meaning"] != learned["meaning"] and there != seen:
            # Another run learned something else meanwhile: neither is kept.
            clashes.append(key)
        else:
            others.append(there if there and there["meaning"] == learned["meaning"] else learned)
        if others:
            data["questions"][key] = others
        else:
            data["questions"].pop(key, None)


def load(directory: Path | str, log) -> Snapshot:
    """Load CURRENT. A missing cache is empty; a bad one is logged, left in place and not used."""
    directory = Path(directory)
    version, data, refused = _load_data(directory)
    if refused:
        log.write("cache_refused", reason=refused)
    return Snapshot(directory, version, data)


def rollback(directory: Path | str, version: int) -> None:
    """Point CURRENT at an existing, readable version. No version file is deleted."""
    directory = Path(directory)
    try:
        _read(directory, version)
    except (OSError, ValueError) as error:
        raise CacheError(f"no usable version {version}") from error
    temporary = directory / "CURRENT.tmp"
    temporary.write_text(str(version), encoding="utf-8")
    os.replace(temporary, directory / "CURRENT")


def command(args) -> int:
    """`hireloop cache show | rollback <version>`."""
    directory = Path(args.cache)
    if args.action == "rollback":
        try:
            rollback(directory, args.version)
        except CacheError as error:
            print(f"hireloop: {error}")
            return 1
    version, data, refused = _load_data(directory)
    if refused:
        print(f"cache refused: {refused}")
        return 1
    print(f"version {version}: " + ", ".join(f"{len(data[level])} {level}" for level in _LEVELS))
    return 0
