"""What several people on one PC may share: how a system looks, and what a question means (systemdesign §5).

``shared/systems.json`` has no field for a company, a job, a run, a time or a person. ``publish`` is its
only writer and builds every entry field by field from an allow-list; nothing is copied from a person's
cache. A value of the person blocks a wording unless its field is on the free list, so a field added later
blocks by itself. When in doubt it is withheld: the price is one more AI call, never a leak.
"""

import json
import os
import re
from dataclasses import asdict
from pathlib import Path

from urllib.parse import urlsplit

from hireloop import cache, fields, meanings, pages, profile as profiles, worked
from hireloop.runlog import read_run
from hireloop.text import normalise

FILE = "systems.json"
SCHEMA = 1
# Only systems many companies use, known by name; a site known by its own address stays with the person.
SYSTEMS = {name: domain for domain, name in pages._SYSTEMS.items()}
# Fields whose values many people have, so that they tell nobody apart.
_KINDS_OF_MARK = ("assets", "names", "form")
_HOSTS_OF_A_SYSTEM = ("boards", "job-boards", "cdn", "static", "assets", "js")  # never a company's own first part
_SERVICE_NAMES = frozenset(word for pair in profiles._SERVICES.items() for part in pair for word in part.split())
_EMPLOYERS = ("current_company", "prior_employers", "interviewed_companies", "relative_companies")
FREE = frozenset({"skills", "facts.languages", "facts.current_title", "facts.degree", "facts.field_of_study",
                  "facts.state", "facts.country_of_residence", "facts.phone_country"})
_NAMES = ("first_name", "last_name", "full_name", "preferred_name")
_SENTENCE_END = re.compile(r"[.?!:]\s*$")
_PARTS = re.compile(r"[,;|()/@\n]|\s[-–—]\s|\bat\b")
_LEGAL = re.compile(r"\b(?:inc|llc|ltd|limited|gmbh|corp|co|plc|ag)\b")

_ENTRY = {"context": cache._text_or_none, "options_fingerprint": cache._text_or_none, "meaning": cache._A_MEANING,
          "options": {str: str}, "learned_by": lambda v: v == "ai"}  # never a person's own reading
_SYSTEM = {"marks": {str: [str]}, "standard": {str: cache._A_MEANING}}


def empty() -> dict:
    return {"schema": SCHEMA, "version": 0, "systems": {}, "questions": {}}


def load(directory: Path | str | None) -> dict:
    """The shared file; a missing one, or one with anything it has no field for, counts as empty."""
    if directory is None:
        return empty()
    try:
        return _checked(json.loads((Path(directory) / FILE).read_text(encoding="utf-8")))
    except Exception:  # any failure to read or check: not used
        return empty()


def _checked(data) -> dict:
    """The data as the file may hold it, or an error. Used on what is read and on what is about to be written."""
    cache._expect(isinstance(data, dict) and data.keys() == empty().keys() and data["schema"] == SCHEMA, "top")
    cache._check(data, {"schema": int, "version": int, "systems": {str: _SYSTEM},
                        "questions": {str: [_ENTRY]}}, "shared")
    cache._expect(data["systems"].keys() <= SYSTEMS.keys(), "systems")
    cache._expect(all(s.get("marks", {}).keys() <= set(_KINDS_OF_MARK) for s in data["systems"].values()), "marks")
    cache._expect(all(_may_share(e["meaning"].get("meaning")) for entries in data["questions"].values()
                      for e in entries), "meaning")
    return data


def _may_share(meaning) -> bool:
    """A meaning of the fixed list that answers no legal question and gives no consent."""
    # nor "this is a check for humans": a shared entry must never decide what is left to the person
    return meaning not in (None, "custom", "unknown") \
        and meanings.KINDS.get(meaning) not in (None, "legal", "consent", "check")


def _put_aside_if_unreadable(directory: Path) -> None:
    """A file that cannot be used is kept as ``systems.json.bad``, never written over."""
    path = directory / FILE
    if not path.exists():
        return
    try:
        _checked(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        os.replace(path, directory / (FILE + ".bad"))


class Private:
    """The words of one person that may not stand in anything shared."""

    def __init__(self, profile: dict, answers: dict, companies):
        self.phrases, self.short_names = set(), set()
        facts = profile.get("facts", {})
        self.state = normalise(str(facts.get("state", "")), "")
        for name, value in facts.items():
            if name in _NAMES:
                for word in str(value).split():
                    # Will, May and An are also words of a form: those are compared as a name is written.
                    (self.short_names.add(word.strip(".,")) if len(word) <= 4 else self._block(word))
                if " " in str(value).strip():
                    self._block(value)
                continue
            if name in _EMPLOYERS:
                for company in value if isinstance(value, list) else str(value or "").split(", "):
                    self._company(company)
            self._field(f"facts.{name}", value)
        for book in (profile.get("answer_book", {}), answers):
            for key, value in book.items():
                self._value(value)
                self._company(key.rsplit("|", 1)[1] if "|" in key else "")
        for key in profile.get("agreed", {}):
            self._company(key.rsplit("|", 1)[1] if "|" in key else "")
        for company in companies:
            self._company(company)

    def _field(self, path: str, value) -> None:
        entry = fields.by_path().get(path)
        if path in FREE or (entry and (entry.control == "yes_no" or entry.choices or entry.control == "countries")):
            return
        self._value(value)

    def _value(self, value) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, dict):
            for item in value.values():
                self._value(item)
        elif isinstance(value, list):
            for item in value:
                self._value(item)
        else:
            text = str(value).strip()
            if text.lower() in ("yes", "no") or (text.isdigit() and len(text) <= 4):
                return
            if _is_country(text) or text.lower() in _SERVICE_NAMES:
                return
            # An address of mail or of a page is one thing: its pieces are ordinary words.
            parts = () if "@" in text or "://" in text else _PARTS.split(text)
            self._block(text)
            for part in parts:  # "Engineer at Acme, Lahore": the company and the town too
                part = part.strip()
                if not (_is_country(part) or part.lower() in _SERVICE_NAMES or normalise(part, "") == self.state):
                    self._block(part)

    def _company(self, name) -> None:
        """A company of the person's; one of two letters (EY, HP) is compared as it is written."""
        name = str(name or "").strip()
        short = re.sub(r"(?i)\b(?:inc|llc|ltd|limited|gmbh|corp|co|plc|ag)\b\.?", "", name).strip(" .,")
        if 0 < len(short) <= 2:
            self.short_names.add(short)
        self._block(name)

    def _block(self, text) -> None:
        for words in (normalise(str(text), ""), " ".join(_LEGAL.sub(" ", normalise(str(text), "")).split())):
            if len(words) >= 3 and not (words.isdigit() and len(words) <= 4) and words not in ("yes", "the", "and"):
                self.phrases.add(words)

    def in_text(self, *texts) -> bool:
        for text in texts:
            if not text:
                continue
            words = f" {normalise(str(text), '')} "
            if any(f" {phrase} " in words for phrase in self.phrases):
                return True
            for name in self.short_names:
                for found in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", str(text)):
                    before = str(text)[:found.start()]
                    if name.isupper() and len(name) <= 2:  # EY, HP: wherever it stands
                        return True
                    if name[:1].isupper() and before.strip() and not _SENTENCE_END.search(before):
                        return True
        return False


def _is_country(text: str) -> bool:
    from hireloop.app import valid

    return bool(valid.country(text))


def _worked_for(path: Path) -> set[str]:
    """The companies named in what was worked out: a key's scope is "host|name", "page:<address>" or "*"."""
    try:
        scopes = [json.loads(key)[2] for key in json.loads(path.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError, IndexError):
        return set()
    found = set()
    for scope in scopes:
        if scope.startswith("page:"):
            found.add(urlsplit(scope[5:]).path.strip("/").split("/")[0])
        elif "|" in scope:
            found.add(scope.rsplit("|", 1)[1])
    return found - {""}


def person_words(profile_path, runs_dir, job=None, lent: tuple = ({}, {})) -> Private:
    """What of this person must be kept out: details, saved answers, and every company of their applications."""
    profile_path, runs_dir = Path(profile_path), Path(runs_dir)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    # ``lent``: what this run holds in memory only, the answers for this application and the agreements.
    for part, given in zip(("answer_book", "agreed"), lent):
        profile[part] = profile.get(part, {}) | dict(given)
    answers = profile_path.with_name(f"{profile_path.stem}.answers.json")
    answers = json.loads(answers.read_text(encoding="utf-8"))["answers"] if answers.exists() else {}
    companies = set()
    for path in runs_dir.glob("*.jsonl"):
        for line in read_run(path)[0]:
            if line.get("event") == "run_start":
                found = line.get("job") or {}
                companies.add(found.get("company_name") or "")
                companies.add(found.get("company") or "")
    companies |= _worked_for(profile_path.with_name(worked.FILE))  # also where the runs are gone
    if job is not None:  # this job's own becomes {company}; publish withholds what still names it
        companies -= {job.company_name, job.company}
    return Private(profile, answers, companies)


def from_cache(directory, profile_path, runs_dir, cache_dir) -> None:
    """Build ``shared/`` from a person's own cache, for the move of one person's data.

    Systems only: a cache entry says neither which job it came from nor on which site, and its wording is
    lower-cased, so no question of it can be judged."""
    if not Path(profile_path).exists():
        return
    version, data, refused = cache._load_data(Path(cache_dir))
    if refused or not version:
        return
    systems = {name: {"marks": recipe.get("recognise", {}).get("marks", {}), "standard": recipe.get("standard", {})}
               for name, recipe in data["site_types"].items()}
    publish(directory, person_words(profile_path, runs_dir), systems=systems, questions=[], company="")


def publish(directory: Path | str, private: Private, *, systems: dict, questions: list, company: str,
            address: str = "", site: str = "") -> bool:
    """Add to ``shared/`` what of one run may be shared. The only writer of that file.

    ``systems``: ``{name: {"marks": {kind: set}, "standard": {id: meaning dict}}}``.
    ``questions``: ``(label, context, meaning, options, learned_by, fixed_options, options_fingerprint)``;
    ``fixed_options`` says the choices stood on the page and were not found by typing something.
    Wordings are shared only from a ``site`` of ``SYSTEMS`` and when ``company``, the company named by this
    job, is known: otherwise its name could not be taken out. ``address`` is its piece of the link.
    Returns whether the file changed.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    names = _job_names(company, address)
    with cache.locked(directory) as held:
        if not held:
            return False
        _put_aside_if_unreadable(directory)
        data = load(directory)
        before = json.dumps(data, sort_keys=True)
        for name, found in systems.items():
            if name in SYSTEMS:
                _add_system(data["systems"].setdefault(name, {"marks": {}, "standard": {}}), name, found,
                            private, names)
        for question in questions if company and site in SYSTEMS else ():
            _add_question(data["questions"], question, company, names, private)
        if json.dumps(data, sort_keys=True) == before:
            return False
        data["version"] += 1
        _checked(data)  # one bad entry would empty the whole file at its next reading: then nothing is written
        temporary = directory / (FILE + ".tmp")
        temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        os.replace(temporary, directory / FILE)
        return True


def _job_names(*given: str) -> set[str]:
    """This job's company as it may be written: the name, without its legal form, and the link's piece."""
    found = set()
    for name in given:
        words = normalise(name or "", "")
        found |= {words, " ".join(_LEGAL.sub(" ", words).split())}
    return found - {""}


def _names_job(text, names: set[str]) -> bool:
    """Also run together, as in a form id or a host name."""
    words = f" {normalise(str(text or ''), '')} "
    run_together = re.sub(r"[^a-z0-9]", "", str(text or "").lower())
    return any(f" {name} " in words or (len(name) >= 3 and name.replace(" ", "") in run_together) for name in names)


def _add_system(kept: dict, name: str, found: dict, private: Private, names: set[str]) -> None:
    domain = SYSTEMS[name]

    def fine(value) -> bool:
        return not (private.in_text(value) or _names_job(value, names))

    hosts = {domain, *(f"{first}.{domain}" for first in _HOSTS_OF_A_SYSTEM)}
    for kind, values in (found.get("marks") or {}).items():
        if kind not in _KINDS_OF_MARK:
            continue
        if kind == "assets":  # a company's own host (Workday names them so) is not on the list
            values = [v for v in values if v in hosts]
        elif kind == "form":  # the words of the address hold the company and the job
            values = [v for v in values if not v.startswith("path ")]
        values = [v for v in values if fine(v)]
        if values:
            kept["marks"][kind] = sorted(set(kept["marks"].get(kind, [])) | set(values))
    for ident, meaning in (found.get("standard") or {}).items():
        if meanings.KINDS.get(meaning["meaning"]) in ("contact", "document") and fine(ident):
            kept["standard"][ident] = meaning


def _add_question(kept: dict, question: tuple, company: str, names: set[str], private: Private) -> None:
    label, context, meaning, options, learned_by, fixed, fingerprint = question
    if learned_by != "ai" or not _may_share(meaning.meaning) or meaning.meaning in cache.AI_UNTRUSTED:
        return
    if not fixed:
        if fingerprint:  # the choices settle the meaning, and they may hold what was typed
            return
        options = {}
    key = normalise(label, company)
    said = [key.replace("{company}", " "), context, meaning.employer, meaning.detail, *options, *options.values()]
    if private.in_text(label, *said[1:]) or private.in_text(said[0]) \
            or any(_names_job(text, names) for text in said):
        return
    entry = {"context": context, "options_fingerprint": fingerprint, "meaning": asdict(meaning),
             "options": dict(options), "learned_by": learned_by}
    others = [e for e in kept.get(key, [])
              if (e["context"], e["options_fingerprint"]) != (context, fingerprint)]
    kept[key] = [*others, entry]
