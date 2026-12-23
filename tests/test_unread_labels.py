"""A label that is one of the field's own answers is not a question (ini-51r.10, qa2 nium then livekit)."""

import json

import pytest

from hireloop import agent, cache, meanings
from hireloop.types import Field, Meaning, Option
from tests.test_agent import FORM, apply, page, serve  # noqa: F401  (fixtures)

YES_NO = (Option("Yes", "y"), Option("No", "n"))


def field(label, options=YES_NO):
    return Field(key=label.lower().strip("*? "), label=label, control="radio", options=options, required=True)


@pytest.mark.parametrize("label", ["", "Yes", "yes*", "No", "Other", "Yes / No", "Berlin office"])
def test_an_answer_is_not_a_question(label):
    bare = field(label, YES_NO + (Option("Berlin office", "b"),))
    assert not meanings.is_question(bare)
    for reading in (Meaning("willing_onsite", polarity="positive"),
                    Meaning("needs_sponsorship", "JOB", "now_or_future", "positive")):
        assert meanings.guard(bare, reading) == meanings.UNKNOWN


def test_a_real_question_that_contains_the_word_yes_still_is_one():
    real = field("If yes, are you willing to work onsite?")
    assert meanings.is_question(real)
    assert meanings.guard(real, Meaning("willing_onsite", polarity="positive")) != meanings.UNKNOWN


class Log:
    def write(self, *args, **kwargs):
        pass


def test_a_saved_meaning_for_such_a_label_is_neither_written_nor_used(tmp_path):
    snap = cache.load(tmp_path, Log(), meanings.VERSION)
    with pytest.raises(cache.CacheError):
        snap.learn_question(field("Yes"), Meaning("willing_onsite", polarity="positive"), {"yes": "yes", "no": "no"}, "ai")
    # a bad entry saved before this rule existed
    real = field("Ready to relocate?")
    snap.learn_question(real, Meaning("willing_onsite", polarity="positive"), {"yes": "yes", "no": "no"}, "ai")
    assert snap.save("r", Log()) == 1
    version = tmp_path / "versions" / "1.json"
    version.write_text(version.read_text(encoding="utf-8").replace('"ready to relocate"', '"yes"'), encoding="utf-8")
    assert cache.load(tmp_path, Log(), meanings.VERSION).question(field("Yes")) is None


NAMELESS = """<fieldset required><label><input type="radio" name="g" id="g1">Yes</label>
  <label><input type="radio" name="g" id="g2">No</label></fieldset><button>Submit application</button>"""


def test_a_nameless_group_is_never_sent_to_the_ai_or_answered(page, monkeypatch, tmp_path):
    asked = []

    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        asked.extend(q["label"] for q in questions)
        return {"answers": [{"n": q["n"], "options": {"Yes": "yes", "No": "no"},
                             "meaning": {"meaning": "willing_onsite", "polarity": "positive"}} for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    serve(page, FORM.replace("<button>Submit application</button>", NAMELESS.replace('type="radio"', 'type="radio" required')))
    for company in ("nium", "livekit"):
        end = apply(page, company, tmp_path)
        assert end["outcome"] == "needs_person", end["reason"]
        assert not page.locator("#g1").is_checked() and not page.locator("#g2").is_checked()
    assert not {"Yes", "No", ""} & set(asked)


@pytest.mark.parametrize("label", ["Select", "Select...", "Choose...", "Please select", "Select one", "Type here...",
                                   "Start typing...", "Search", "Enter ...", "Enter text…", "dd/mm/yyyy",
                                   "MM/DD/YYYY", "Select an option"])
def test_a_placeholder_is_not_a_question(label):
    assert not meanings.is_question(field(label, ()))
    assert meanings.guard(field(label, ()), Meaning("willing_onsite", polarity="positive")) == meanings.UNKNOWN


@pytest.mark.parametrize("label", ["Select the office you prefer", "Search experience (years)",
                                   "Enter your LinkedIn URL", "Which dates can you start?"])
def test_a_question_that_begins_like_a_placeholder_still_is_one(label):
    assert meanings.is_question(field(label, ()))
