"""What the agent learned, as versioned snapshots (systemdesign §5). No field holds an applicant's value."""

import contextlib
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

from hireloop.text import normalise, is_question
from hireloop.types import Field, Job, Locator, Meaning

SCHEMA = 1
LOCK_WAIT_S = 10.0
STALE_S = 60.0  # far longer than any save takes: a lock this old was left behind
NOT_SAVED = "I could not save what I learned: the next application on this site costs the same again."
_LEVELS = ("site_types", "companies", "jobs", "questions")
_LEARNERS = ("ai", "person")
_MEANING = ("meaning", "country", "when", "polarity", "employer", "detail")
# Work status, visa, citizenship and export control: a meaning only the AI gave is neither answered nor kept.
# The agent must stop for a person on these too, in the run that asked the AI.
AI_UNTRUSTED = frozenset({
    "work_authorized", "needs_sponsorship", "authorized_without_sponsorship", "authorized_countries", "visa_type",
    "visa_expiry", "sponsorship_type", "citizenship", "permanent_residency", "export_control", "sanctioned_country",
})


def process_started(pid: int) -> int | None:
    """When this process began, to tell it from a later one with the same number; None when it is gone."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)  # only to ask about it
        if not handle:
            return None
        try:
            code, times = wintypes.DWORD(), [wintypes.FILETIME() for _ in range(4)]
            kernel.GetExitCodeProcess(wintypes.HANDLE(handle), ctypes.byref(code))
            if code.value != 259 or not kernel.GetProcessTimes(wintypes.HANDLE(handle), *map(ctypes.byref, times)):
                return None  # 259: still running
            return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
    except FileNotFoundError:
        if Path("/proc").is_dir():
            return None
    try:
        os.kill(pid, 0)  # no start time to be had here: alive is all that is known
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    return 0


@contextlib.contextmanager
def held_alone(path: Path):
    """Held by one process, and let go by the system when that process ends. Gives False when another has it."""
    with open(path, "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def _take_over(lock: Path) -> None:
    """Remove a lock nobody holds any more: its owner is gone, or it is older than any save.

    One process at a time judges and removes: two that saw the same dead lock would else remove it twice, the
    second time taking away the living lock of the first.
    """
    with held_alone(lock.with_name(".lock.take")) as mine:
        if mine:
            _remove_if_left(lock)


def _remove_if_left(lock: Path) -> None:
    try:
        left, age = lock.read_text(encoding="utf-8"), time.time() - lock.stat().st_mtime
    except OSError:
        return  # gone already, or being written
    try:
        owner = json.loads(left)
        gone = process_started(int(owner["pid"])) != owner["started"]
    except (ValueError, KeyError, TypeError):
        gone = False  # not written yet, or not ours to read: only its age speaks
    if not gone and age < STALE_S:
        return
    aside = lock.with_name(f".lock.left.{os.getpid()}")
    try:
        os.replace(lock, aside)  # only one of two who saw it gets it
        aside.unlink()
    except OSError:
        pass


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

class _Needs(dict):
    """A closed object in which these keys must also be present: a lookup reads them."""

    def __init__(self, spec: dict, *needs: str):
        super().__init__(spec)
        self.needs = frozenset(needs)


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
        _expect(getattr(spec, "needs", frozenset()) <= value.keys(), where)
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


_LOCATOR = _Needs({"by": str, "value": str, "name": _text_or_none}, "by", "value")
_POLICY = {str: _Needs({"method": str, "reason": str}, "method", "reason")}
_A_MEANING = _Needs({name: _text_or_none for name in _MEANING} | {"meaning": str}, "meaning")
_SITE = {
    "recognise": {"hosts": [_address], "markers": [_LOCATOR], "marks": {str: [str]}}, "form_url": _address,
    "pages": [{"id": str, "marker": lambda v: v is None or _check(v, _LOCATOR, "marker") is None,
               "next": lambda v: v is None or _check(v, _LOCATOR, "next") is None}],
    "submit": [_LOCATOR], "standard": {str: _A_MEANING}, "ignore": [_LOCATOR], "policy": _POLICY,
}
_COMPANY = {"name": str, "hosts": [_address], "form_url": _address, "locators": {str: [_LOCATOR]}, "policy": _POLICY}
_JOB = _Needs({"form_fingerprint": str, "field_keys": [str]}, "form_fingerprint", "field_keys")
_QUESTION = {"context": _text_or_none, "options_fingerprint": _text_or_none, "meaning": _A_MEANING,
             "options": {str: str}, "learned_by": lambda v: v in _LEARNERS, "meanings_id": _text_or_none}


def _canonical_ok(label: str, canonical: str) -> bool:
    """yes, no, decline, a country code, or the option's own wording: never anything else."""
    return canonical in ("yes", "no", "decline", label) or bool(re.fullmatch(r"[A-Z]{2}", canonical))


def _validate(data) -> None:
    top = {"schema": int, "version": int, "parent": int, "created": str, "created_by_run": str,
           "site_types": {str: _SITE}, "companies": {str: _COMPANY}, "jobs": {str: _JOB},
           "questions": {str: [_QUESTION]}}
    _expect(isinstance(data, dict) and data.keys() == top.keys()
            and type(data["schema"]) is int and data["schema"] == SCHEMA, "top")
    _check(data, top, "cache")
    for entries in data["questions"].values():
        for entry in entries:
            _expect(entry.keys() == _QUESTION.keys()
                    and entry["meaning"].keys() | {"detail"} == _A_MEANING.keys(), "question")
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
    except Exception as error:  # any failure to read or validate means the file is not used
        return 0, _empty(), type(error).__name__


def meaning_dict(meaning: Meaning) -> dict:
    """As saved: a part that says nothing is left out, so that files written before it was known still read."""
    found = asdict(meaning)
    if found["detail"] is None:
        del found["detail"]
    return found


def _options_fingerprint(field: Field) -> str:
    labels = sorted(normalise(o.label, "") for o in field.options)
    return "sha256:" + hashlib.sha256(json.dumps(labels).encode()).hexdigest()


class Snapshot:
    """One run's view: the version loaded at the start, plus what this run has learned."""

    def __init__(self, directory: Path, version: int, data: dict, meanings_version: str, common: dict | None = None):
        self.directory, self.version = directory, version
        # What this PC shares between people: asked second, never merged into what is saved here.
        self._common = common or {"version": 0, "systems": {}, "questions": {}}
        self.common_version, self.company_name = self._common["version"], ""
        self._meanings_version = meanings_version
        self._data = data
        self._learned: list[tuple] = []

    # lookup: job, company, site type, question

    def site(self, hosts, present) -> tuple[str, dict] | None:
        """The site type known by one of these hosts, else by a marker `present(Locator)` finds."""
        sites = self._data["site_types"]
        for name, recipe in sites.items():
            if set(hosts) & set(recipe.get("recognise", {}).get("hosts", [])):
                return name, copy.deepcopy(recipe)
        for name, recipe in sites.items():
            if any(present(Locator(**m)) for m in recipe.get("recognise", {}).get("markers", [])):
                return name, copy.deepcopy(recipe)
        return None

    def marks(self) -> dict:
        """Each known system's page marks, for recognising it at another address."""
        common = {name: {kind: set(values) for kind, values in system["marks"].items()}
                  for name, system in self._common["systems"].items() if system["marks"]}
        return common | {name: {kind: set(values) for kind, values in recipe["recognise"]["marks"].items()}
                         for name, recipe in self._data["site_types"].items() if recipe.get("recognise", {}).get("marks")}

    def has_own(self, site_type: str) -> bool:
        return site_type in self._data["site_types"]

    def knows_here(self, site_type: str) -> bool:
        """Whether another person on this PC has seen this system."""
        return site_type in self._common["systems"]

    def company(self, site_type: str, company: str) -> dict | None:
        """What differs at one company."""
        return copy.deepcopy(self._data["companies"].get(f"{site_type}/{company}"))

    def form_changed(self, job: Job, field_keys: list[str]) -> bool | None:
        """Whether this job's form differs from last time. None: never seen."""
        known = self._data["jobs"].get(_job_key(job))
        return None if known is None else known["field_keys"] != list(field_keys)

    def knows_company(self, job: Job) -> bool:
        """Whether a form of this company on this kind of site was learned before.

        ``job.company`` is the address piece: good enough to choose between asking and one call, never a name.
        """
        company = f"{job.site_type}/{job.company}"
        # A run that stopped for the person has learned the company's boxes but not the job's whole form.
        return company in self._data["companies"] or any(key.startswith(f"{company}/") for key in self._data["jobs"])

    def standard(self, site_type: str, field: Field) -> Meaning | None:
        """The meaning of a standard control, found by its `name` or `id`."""
        standard = self._data["site_types"].get(site_type, {}).get("standard", {})
        standard = self._common["systems"].get(site_type, {}).get("standard", {}) | standard
        return next((Meaning(**standard[at.value]) for at in field.locators
                     if at.by in ("id", "name") and at.value in standard), None)

    def locators(self, job: Job, field: Field) -> tuple[Locator, ...]:
        """The company's saved locators first, then the field's own."""
        company = self._data["companies"].get(f"{job.site_type}/{job.company}", {})
        saved = tuple(Locator(**at) for at in company.get("locators", {}).get(field.key, []))
        return saved + tuple(at for at in field.locators if at not in saved)

    def method(self, job: Job, step: str) -> tuple[str, str] | None:
        """The method for a step and the level that supplied it."""
        for level, known in (("company", self._data["companies"].get(f"{job.site_type}/{job.company}")),
                             ("site_type", self._data["site_types"].get(job.site_type))):
            if known and step in known.get("policy", {}):
                return known["policy"][step]["method"], level
        return None

    def outdated(self, field: Field) -> bool:
        """This wording was read as "unknown" by the AI, but by a reading that has changed since."""
        fingerprint = _options_fingerprint(field)
        return any(e["learned_by"] == "ai" and e["meaning"]["meaning"] == "unknown"
                   and e["context"] == field.context and e["options_fingerprint"] in (None, fingerprint)
                   and e["meanings_id"] not in (None, self._meanings_version)
                   for e in self._data["questions"].get(field.key, []))

    def question(self, field: Field) -> Entry | None:
        """What this wording meant before: same context, and same options where they mattered."""
        if not is_question(field.label, [o.label for o in field.options]):
            return None  # an entry saved under an answer's wording is ignored, not repaired
        fingerprint = _options_fingerprint(field)
        def usable(entries):
            # A saved `unknown` stands only until the list, rules or guard change.
            return [e for e in entries
                    if e["context"] == field.context and e["options_fingerprint"] in (None, fingerprint)
                    and e.get("meanings_id") in (None, self._meanings_version)
                    and not (e["learned_by"] == "ai" and e["meaning"]["meaning"] in AI_UNTRUSTED)]

        matches = usable(self._data["questions"].get(field.key, [])) or usable(
            self._common["questions"].get(normalise(field.label, self.company_name), []))
        if not matches:
            return None
        best = max(matches, key=lambda e: e["options_fingerprint"] is not None)
        return Entry(Meaning(**best["meaning"]), dict(best["options"]), best["learned_by"])

    # learning: only after the step passed its readback

    def learn_site(self, name: str, recipe: dict) -> None:
        """Remember parts of a site type's recipe."""
        _check(recipe, _SITE, "site_types")
        self._learned.append(("site_types", name, copy.deepcopy(recipe)))

    def learn_company(self, site_type: str, company: str, parts: dict) -> None:
        """Remember what differs at one company."""
        _check(parts, _COMPANY, "companies")
        self._learned.append(("companies", f"{site_type}/{company}", copy.deepcopy(parts)))

    def learn_job(self, job: Job, field_keys: list[str]) -> None:
        """Remember the shape of one job's form."""
        keys = list(field_keys)
        entry = {"form_fingerprint": "sha256:" + hashlib.sha256(json.dumps(keys).encode()).hexdigest(),
                 "field_keys": keys}
        _check(entry, _JOB, "jobs")
        self._learned.append(("jobs", _job_key(job), entry))

    def learn_locators(self, job: Job, field: Field, locators: tuple[Locator, ...]) -> None:
        """Remember what found a field at this company, after its readback passed."""
        self.learn_company(job.site_type, job.company, {"locators": {field.key: [asdict(at) for at in locators]}})

    def learn_method(self, job: Job, step: str, method: str, reason: str, *, level: str = "company") -> None:
        """Remember the method that worked for a step, for this company or its whole site type."""
        _expect(level in ("company", "site_type"), "policy level")
        policy = {"policy": {step: {"method": method, "reason": reason}}}
        if level == "company":
            self.learn_company(job.site_type, job.company, policy)
        else:
            self.learn_site(job.site_type, policy)

    def learn_question(self, field: Field, meaning: Meaning, options: dict, learned_by: str, *,
                       options_settle: bool = False) -> None:
        """Remember a wording. `options` covers every offered option, so no pick can be told from it.

        An `unknown` meaning is saved too, so the same question is not paid for on every run.
        """
        if learned_by == "ai" and meaning.meaning in AI_UNTRUSTED:
            meaning, options = Meaning("unknown"), {}  # kept only so the question is not paid for again
        _expect(is_question(field.label, [o.label for o in field.options]), "label")
        unknown = meaning.meaning == "unknown"
        offered = {normalise(o.label, "") for o in field.options}
        _expect(set(options) == offered or (not options and (unknown or not field.options_complete)), "options")
        entry = {"context": field.context,
                 "options_fingerprint": _options_fingerprint(field) if options_settle else None,
                 "meaning": meaning_dict(meaning), "options": dict(options), "learned_by": learned_by,
                 "meanings_id": self._meanings_version if unknown else None}
        _check(entry, _QUESTION, "questions")
        _expect(all(_canonical_ok(k, v) for k, v in options.items()), "options")
        self._learned.append(("questions", field.key, entry))

    # saving

    def save(self, run_id: str, log) -> int | None:
        """Add this run's learning on top of CURRENT. Returns the new version, or None if none was written."""
        if not self._learned:
            return None
        self.directory.mkdir(parents=True, exist_ok=True)
        with locked(self.directory) as held:
            if not held:
                log.write("error", kind="cache_lock", message="cache not saved: lock held")
                say_not_saved(log)
                return None
            return self._write(run_id, log)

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
                    if part == "recognise":
                        known[part] = _more(known.get(part, {}), value)
                    elif isinstance(value, dict) and isinstance(known.get(part), dict):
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
            # The same meaning read again keeps the entry there, unless the reading has changed since:
            # an "unknown" left with its old version would be bought again on every later visit.
            same = there and (there["meaning"], there["meanings_id"]) == (learned["meaning"], learned["meanings_id"])
            others.append(there if same else learned)
        if others:
            data["questions"][key] = others
        else:
            data["questions"].pop(key, None)


@contextlib.contextmanager
def locked(directory: Path):
    """Hold ``<directory>/.lock`` while writing there. Gives False when it could not be had in time."""
    lock = directory / ".lock"
    deadline = time.monotonic() + LOCK_WAIT_S
    while True:
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(handle, json.dumps({"pid": os.getpid(), "started": process_started(os.getpid())}).encode())
            finally:
                os.close(handle)
            break
        except (FileExistsError, PermissionError):
            _take_over(lock)
            if time.monotonic() >= deadline:
                yield False
                return
            time.sleep(0.05)
    try:
        yield True
    finally:
        lock.unlink(missing_ok=True)


def say_not_saved(log) -> None:
    """A step the person reads: learning that is lost is never lost silently."""
    log.write("step", kind="read", page=0, target="cache", method="rule", level=None, detail={"note": NOT_SAVED},
              ok=False, ms=0)


def _more(old: dict, new: dict) -> dict:
    """What a system is recognised by only grows: a second address does not forget the first."""
    merged = dict(old)
    for name, value in new.items():
        if name == "marks":
            merged[name] = {kind: sorted(set(old.get(name, {}).get(kind, [])) | set(value.get(kind, [])))
                            for kind in {*old.get(name, {}), *value}}
        else:
            merged[name] = old.get(name, []) + [item for item in value if item not in old.get(name, [])]
    return merged


def _job_key(job: Job) -> str:
    return f"{job.site_type}/{job.company}/{job.job_id}"


def load(directory: Path | str, log, meanings_version: str, common: dict | None = None) -> Snapshot:
    """Load CURRENT. A missing cache is empty; a bad one is logged, left in place and not used."""
    directory = Path(directory)
    version, data, refused = _load_data(directory)
    if refused:
        log.write("cache_refused", reason=refused)
    return Snapshot(directory, version, data, meanings_version, common)


def rollback(directory: Path | str, version: int) -> None:
    """Point CURRENT at an existing, readable version. No version file is deleted."""
    directory = Path(directory)
    try:
        _read(directory, version)
    except Exception as error:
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
