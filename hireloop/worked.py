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


def _all(cv_lines: list[dict], details: dict, page: str = "") -> str:
    """A fingerprint of everything an answer could have come from."""
    whole = json.dumps([_usable(cv_lines), details, page], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(whole.encode("utf-8")).hexdigest()


def _key(question: str, options: list, scope: str) -> str:
    return json.dumps([" ".join(question.split()).casefold(), list(options), scope], ensure_ascii=False)


class Memory:
    """A sentence that rests on a job's page is kept for that job, one about the company for that company, one
    about the person for all. "Nothing known", and a "No" because nothing shows it, hold only while what they
    were judged from is unchanged: the CV lines, the details, and for a job or company the page's words."""

    def __init__(self, folder: Path | str, cv_lines: list[dict], details: dict, company: str, job: str = "",
                 page: str = ""):
        """``company``: whose answers those are that ask about the company; ``job``: the job's own address
        ("page:<address>") and ``page`` its words."""
        self.path = Path(folder) / FILE
        self.cv_lines, self.details, self.company = cv_lines, details, company
        self.job, self.page = job or company, page
        self.kept, self.new = self._read(), {}
        self.sentences: set = set()  # the sentences that may be said now (pick.py)

    def _read(self) -> dict:
        try:
            return dict(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return {}

    def recall(self, question: str, options: list, limit: int | None = None) -> dict | None:
        """The answer kept for this question, ``{}`` for "nothing known", None when it has to be asked."""
        for scope in dict.fromkeys((self.job, self.company, "*")):
            entry = self.kept.get(_key(question, options, scope))
            if entry is None:
                continue
            if "near" in entry:  # rests on the CV and the details alone, whichever job asks
                if entry.get("all") == _all(self.cv_lines, self.details):  # none in an older entry: asked again
                    return {"near": entry["near"]}
            elif "nothing" in entry:
                if entry["nothing"] == _all(self.cv_lines, self.details, self.page if entry.get("page", True) else ""):
                    return {}
            elif "all" in entry and entry["all"] != _all(self.cv_lines, self.details):
                continue  # a "No" by absence: any new line or detail may be the thing that was missing
            elif not set(entry["answer"].get("sentences") or []) <= self.sentences:
                continue  # one of them was struck out or changed since
            elif set(entry["rests_on"]["lines"]) <= set(_usable(self.cv_lines)) \
                    and all(self.details.get(name) == value for name, value in entry["rests_on"]["details"].items()) \
                    and not (limit and len(entry["answer"]["text"]) > limit):  # never cut to fit this box
                return entry["answer"]
        return None

    def keep(self, question: str, options: list, about_company: bool, answer: dict | None,
             near: str | None = None) -> None:
        """``answer`` as ``drafts.write`` gave it, or None: nothing known."""
        if answer is None and near:  # a "No" held back: the same line holds it back at the next job
            entry, scope = {"near": near, "all": _all(self.cv_lines, self.details)}, \
                self.company if about_company else "*"
        elif answer is None:  # asked again when the CV or a detail says more, and about a company when its page does
            entry = {"nothing": _all(self.cv_lines, self.details, self.page if about_company else ""),
                     "page": about_company}
            scope = self.job if about_company else "*"
        elif "used_lines" not in answer:  # a choice that only declines to say
            return
        else:
            entry = {"answer": answer, "rests_on": {
                "lines": answer["used_lines"],
                "details": {name: self.details.get(name) for name in answer["used_details"]}}}
            if answer.get("absent"):
                entry["all"] = _all(self.cv_lines, self.details)
            scope = self.job if answer["page"] else self.company if about_company else "*"
        self.new[_key(question, options, scope)] = self.kept[_key(question, options, scope)] = entry

    def save(self) -> None:
        # Read again right before writing: another run may have kept something meanwhile.
        temporary = self.path.with_name(FILE + ".tmp")
        temporary.write_text(json.dumps(self._read() | self.new, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(temporary, self.path)
