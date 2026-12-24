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

from hireloop import cache, countries, fields, meanings, pages
from hireloop.runlog import read_run
from hireloop.text import normalise
from hireloop.types import Meaning

FILE = "systems.json"
SCHEMA = 1
# Only systems many companies use, known by name; a site known by its own address stays with the person.
SYSTEMS = {name: domain for domain, name in pages._SYSTEMS.items()}
# Fields whose values many people have, so that they tell nobody apart.
FREE = frozenset({"skills", "facts.languages", "facts.current_title", "facts.degree", "facts.field_of_study",
                  "facts.state", "facts.country_of_residence", "facts.phone_country"})
_NAMES = ("first_name", "last_name", "full_name", "preferred_name")
_SENTENCE_END = re.compile(r"[.?!:]\s*$")
_PARTS = re.compile(r"[,;|()/@\n]|\s[-–—]\s|\bat\b")
_LEGAL = re.compile(r"\b(?:inc|llc|ltd|limited|gmbh|corp|co|plc|ag)\b")

_ENTRY = {"context": cache._text_or_none, "options_fingerprint": cache._text_or_none, "meaning": cache._A_MEANING,
          "options": {str: str}, "learned_by": lambda v: v in cache._LEARNERS}
_SYSTEM = {"marks": {str: [str]}, "standard": {str: cache._A_MEANING}}


def empty() -> dict:
    return {"schema": SCHEMA, "version": 0, "systems": {}, "questions": {}}


def load(directory: Path | str | None) -> dict:
    """The shared file; a missing one, or one with anything it has no field for, counts as empty."""
    if directory is None:
        return empty()
    try:
        data = json.loads((Path(directory) / FILE).read_text(encoding="utf-8"))
        cache._expect(isinstance(data, dict) and data.keys() == empty().keys() and data["schema"] == SCHEMA, "top")
        cache._check(data, {"schema": int, "version": int, "systems": {str: _SYSTEM},
                            "questions": {str: [_ENTRY]}}, "shared")
        cache._expect(data["systems"].keys() <= SYSTEMS.keys(), "systems")
        return data
    except Exception:  # any failure to read or check: not used
        return empty()


class Private:
    """The words of one person that may not stand in anything shared."""

    def __init__(self, profile: dict, answers: dict, companies):
        self.phrases, self.short_names = set(), set()
        facts = profile.get("facts", {})
        for name, value in facts.items():
            if name in _NAMES:
                for word in str(value).split():
                    # Will, May and An are also words of a form: those are compared as a name is written.
                    (self.short_names.add(word.strip(".,")) if len(word) <= 4 else self._block(word))
            self._field(f"facts.{name}", value)
        for book in (profile.get("answer_book", {}), answers):
            for key, value in book.items():
                self._value(value)
                self._block(key.rsplit("|", 1)[1] if "|" in key else "")
        for key in profile.get("agreed", {}):
            self._block(key.rsplit("|", 1)[1] if "|" in key else "")
        for company in companies:
            self._block(company)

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
            if countries.country_name(text) or _is_country(text):
                return
            # An address of mail or of a page is one thing: its pieces are ordinary words.
            parts = () if "@" in text or "://" in text else _PARTS.split(text)
            for part in (text, *parts):  # "Engineer at Acme, Lahore": the company and the town too
                self._block(part)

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
                    if name[:1].isupper() and before.strip() and not _SENTENCE_END.search(before):
                        return True
        return False


def _is_country(text: str) -> bool:
    from hireloop.app import valid

    return bool(valid.country(text))


def person_words(profile_path, runs_dir, job=None) -> Private:
    """What of this person must be kept out: details, saved answers, and every company of their applications."""
    profile_path, runs_dir = Path(profile_path), Path(runs_dir)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    answers = profile_path.with_name(f"{profile_path.stem}.answers.json")
    answers = json.loads(answers.read_text(encoding="utf-8"))["answers"] if answers.exists() else {}
    companies = set()
    for path in runs_dir.glob("*.jsonl"):
        for line in read_run(path)[0]:
            if line.get("event") == "run_start":
                found = line.get("job") or {}
                companies.add(found.get("company_name") or "")
                companies.add(found.get("company") or "")
    if job is not None:  # this job's own becomes {company}; publish withholds what still names it
        companies -= {job.company_name, job.company}
    return Private(profile, answers, companies)


def from_cache(directory, profile_path, runs_dir, cache_dir) -> None:
    """Build ``shared/`` from a person's own cache, for the move of one person's data. No options: the
    cache does not say whether they were found by typing."""
    if not Path(profile_path).exists():
        return
    version, data, refused = cache._load_data(Path(cache_dir))
    if refused or not version:
        return
    systems = {name: {"marks": recipe.get("recognise", {}).get("marks", {}), "standard": recipe.get("standard", {})}
               for name, recipe in data["site_types"].items()}
    # A cache entry has no job, so no company name can be taken out of it: the person's companies block it.
    questions = [(key, entry["context"], Meaning(**entry["meaning"]), {}, entry["learned_by"], False,
                  entry["options_fingerprint"])
                 for key, entries in data["questions"].items() for entry in entries]
    publish(directory, person_words(profile_path, runs_dir), systems=systems, questions=questions,
            company="{company}")


def publish(directory: Path | str, private: Private, *, systems: dict, questions: list, company: str,
            address: str = "") -> bool:
    """Add to ``shared/`` what of one run may be shared. The only writer of that file.

    ``systems``: ``{name: {"marks": {kind: set}, "standard": {id: meaning dict}}}``.
    ``questions``: ``(label, context, meaning, options, learned_by, fixed_options, options_fingerprint)``;
    ``fixed_options`` says the choices stood on the page and were not found by typing something.
    ``company`` is the company named by this job; without it no wording is shared, because its name could
    not be taken out. ``address`` is its piece of the link. Returns whether the file changed.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with cache.locked(directory) as held:
        if not held:
            return False
        data = load(directory)
        before = json.dumps(data, sort_keys=True)
        for name, found in systems.items():
            if name in SYSTEMS:
                _add_system(data["systems"].setdefault(name, {"marks": {}, "standard": {}}), name, found, private)
        for question in questions if company else ():
            _add_question(data["questions"], question, company, address, private)
        if json.dumps(data, sort_keys=True) == before:
            return False
        data["version"] += 1
        temporary = directory / (FILE + ".tmp")
        temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        os.replace(temporary, directory / FILE)
        return True


def _add_system(kept: dict, name: str, found: dict, private: Private) -> None:
    domain = SYSTEMS[name]
    for kind, values in (found.get("marks") or {}).items():
        if kind == "assets":  # only what comes from the system's own domain
            values = [v for v in values if v == domain or v.endswith("." + domain)]
        elif kind == "form":  # the words of the address hold the company and the job
            values = [v for v in values if not v.startswith("path ")]
        values = [v for v in values if not private.in_text(v)]
        if values:
            kept["marks"][kind] = sorted(set(kept["marks"].get(kind, [])) | set(values))
    for ident, meaning in (found.get("standard") or {}).items():
        if meanings.KINDS.get(meaning["meaning"]) in ("contact", "document") and not private.in_text(ident):
            kept["standard"][ident] = meaning


def _add_question(kept: dict, question: tuple, company: str, address: str, private: Private) -> None:
    label, context, meaning, options, learned_by, fixed, fingerprint = question
    name = meaning.meaning
    if name not in meanings.KINDS or name in ("custom", "unknown") \
            or (learned_by == "ai" and name in cache.AI_UNTRUSTED):
        return
    if private.in_text(label, context, meaning.employer):
        return
    if not fixed:
        if fingerprint:  # the choices settle the meaning, and they may hold what was typed
            return
        options = {}
    elif private.in_text(*options):
        return
    moved = company == "{company}"  # from the cache: the label is its key already, and no company is known
    key = label if moved else normalise(label, company)
    rest = f" {key.replace('{company}', ' ')} {normalise(context or '', '')} "
    if private.in_text(rest) or any(f" {name} " in rest for name in
                                    (normalise(company, ""), normalise(address, "")) if name and not moved):
        return
    entry = {"context": context, "options_fingerprint": fingerprint, "meaning": asdict(meaning),
             "options": dict(options), "learned_by": learned_by}
    others = [e for e in kept.get(key, [])
              if (e["context"], e["options_fingerprint"]) != (context, fingerprint)]
    kept[key] = [*others, entry]
