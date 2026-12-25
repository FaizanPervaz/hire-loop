"""Which required questions of 25 real public forms the app may never work out, each with its reason.

A question the person has answered must not stay empty because a word like "role" or "AI" stands in it.
data/barred_reasons.json names every question that may be barred. A new bar without a reason is a red, and so
is opening one that must stay the person's own.
"""
import json
from pathlib import Path

from hireloop.agent import Run
from hireloop.types import Field, Option

DATA = Path(__file__).parent / "data"
QUESTIONS = json.loads((DATA / "required_questions.json").read_text(encoding="utf-8"))
REASONS = json.loads((DATA / "barred_reasons.json").read_text(encoding="utf-8"))


def barred(q: dict) -> bool:
    field = Field(key=q["label"], label=q["label"], control=q["control"], required=True, help=q["help"],
                  options=tuple(Option(o) for o in q["options"]))
    return not Run.may_work_out(None, field, None)


def test_every_barred_question_has_its_reason():
    new = sorted({q["label"] for q in QUESTIONS if barred(q) and q["label"] not in REASONS})
    assert not new, f"{len(new)} questions are barred and no reason is written down:\n" + "\n".join(new)


def test_what_must_stay_the_persons_own_is_still_barred():
    opened = sorted({q["label"] for q in QUESTIONS
                     if REASONS.get(q["label"], {}).get("stays_barred") and not barred(q)})
    assert not opened, f"{len(opened)} questions may now be worked out and must not:\n" + "\n".join(opened)


def test_the_two_files_fit_each_other():
    assert len(QUESTIONS) > 200
    assert not set(REASONS) - {q["label"] for q in QUESTIONS}
