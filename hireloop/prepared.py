"""The person's prepared answers from a file, for the counted runs. An invented person's only.

The file is one JSON object, question text -> answer, and optionally "companies": {company name: the same object},
whose answers win at that company. "Yes" to a box or a Yes/No statement is the person's agreement to that text.
"""

import json
from dataclasses import replace
from pathlib import Path

from hireloop.profile import LENT, Profile
from hireloop.text import normalise


def load(path: Path | str) -> dict:
    """The file, refused when it is not of the stated form."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    groups = [data, *data.get("companies", {}).values()] if isinstance(data, dict) else []
    if not groups or not all(isinstance(value, str) for group in groups if isinstance(group, dict)
                             for name, value in group.items() if name != "companies") \
            or not all(isinstance(group, dict) for group in groups):
        raise ValueError("the answers file must be an object of question text -> answer text")
    return data


def for_company(data: dict, company: str | None) -> dict[str, str]:
    """Question text -> answer for one company."""
    general = {name: value for name, value in data.items() if name != "companies"}
    theirs = {normalise(name, ""): group for name, group in data.get("companies", {}).items()}
    return general | theirs.get(normalise(company or "", ""), {})


def invented_only(profile_path: Path | str) -> None:
    """A file of answers is never given to a run of a real person."""
    if json.loads(Path(profile_path).read_text(encoding="utf-8")).get("fictional") is not True:
        raise ValueError("an answers file is for an invented test person only")


def lend(profile: Profile, data: dict, company: str | None, wording: str) -> Profile:
    """The profile with these answers lent for one run, under the keys the agent looks them up by."""
    book, agreed = dict(profile.answer_book), dict(profile.agreed)
    for question, value in for_company(data, company).items():
        for name in {company or "", wording or ""}:
            key = f"{normalise(question, name)}|{LENT}"
            book[key] = value
            if value.strip().casefold() == "yes":
                agreed[key] = "prepared"
    return replace(profile, answer_book=book, agreed=agreed)
