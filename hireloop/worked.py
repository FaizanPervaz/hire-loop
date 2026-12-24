"""What was worked out for the person, kept so that it is not worked out again (ini-51r.46, arch W1).

``worked.json`` lies in the person's folder and goes with their data; it is in no log and not in shared/.
An answer holds while the CV lines and details it rests on stand unchanged. "Nothing known" holds until the
person has added or changed anything. A call that failed keeps nothing.
"""

import hashlib
import json
import os
from pathlib import Path

FILE = "worked.json"


def _usable(cv_lines: list[dict]) -> list[str]:
    return sorted(line["text"] for line in cv_lines if line.get("not_done") is False)


def _all(cv_lines: list[dict], details: dict) -> str:
    """A fingerprint of everything an answer could have come from."""
    whole = json.dumps([_usable(cv_lines), details], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(whole.encode("utf-8")).hexdigest()


def _key(question: str, options: list, scope: str) -> str:
    return json.dumps([" ".join(question.split()).casefold(), list(options), scope], ensure_ascii=False)


class Memory:
    def __init__(self, folder: Path | str, cv_lines: list[dict], details: dict, company: str):
        """``company``: whose answers those are that rest on the job page or ask about the company."""
        self.path = Path(folder) / FILE
        self.cv_lines, self.details, self.company = cv_lines, details, company
        try:
            self.kept = dict(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.kept = {}

    def recall(self, question: str, options: list) -> dict | None:
        """The answer kept for this question, ``{}`` for "nothing known", None when it has to be asked."""
        for scope in (self.company, "*"):
            entry = self.kept.get(_key(question, options, scope))
            if entry is None:
                continue
            if "nothing" in entry:
                if entry["nothing"] == _all(self.cv_lines, self.details):
                    return {}
            elif set(entry["rests_on"]["lines"]) <= set(_usable(self.cv_lines)) \
                    and all(self.details.get(name) == value for name, value in entry["rests_on"]["details"].items()):
                return entry["answer"]
        return None

    def keep(self, question: str, options: list, about_company: bool, answer: dict | None) -> None:
        """``answer`` as ``drafts.write`` gave it, or None: nothing known."""
        if answer is None or "used_lines" not in answer:  # nothing, or a choice that only declines to say
            entry = {"nothing": _all(self.cv_lines, self.details)} if answer is None else None
            scope = self.company if about_company else "*"
        else:
            entry = {"answer": answer, "rests_on": {
                "lines": answer["used_lines"],
                "details": {name: self.details.get(name) for name in answer["used_details"]}}}
            scope = self.company if about_company or answer["page"] else "*"
        if entry is not None:
            self.kept[_key(question, options, scope)] = entry

    def save(self) -> None:
        temporary = self.path.with_name(FILE + ".tmp")
        temporary.write_text(json.dumps(self.kept, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(temporary, self.path)
