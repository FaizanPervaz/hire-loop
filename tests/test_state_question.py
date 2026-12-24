"""Which state you live in, asked about named countries (Affirm, super 04:4x item 4)."""

from pathlib import Path

import pytest

from hireloop import agent, meanings
from hireloop.text import normalise
from hireloop.types import Field, Meaning, Option

ROOT = Path(__file__).resolve().parents[1]
ASKED = "Which U.S. State or Canadian Province do you reside in?*"


def field(label):
    return Field(key=normalise(label, "Affirm"), label=label, control="combobox", required=True,
                 options=(Option("California"), Option("Alberta")))


def test_the_reading_the_ai_gave_is_kept():
    assert meanings.guard(field(ASKED), Meaning("state")).meaning == "state"


@pytest.mark.parametrize("residence,label,answered", [
    ("US", ASKED, True), ("CA", "Which U.S. state or Canada province do you live in?*", True),
    ("DE", ASKED, False), ("US", "Which Canada province do you live in?*", False),
    ("US", "Which state or province do you currently live in?*", True),
])
def test_the_state_is_given_only_to_a_question_about_where_the_person_lives(residence, label, answered):
    profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    profile.facts.update({"state": "California", "country_of_residence": residence})
    found = profile.answer(Meaning("state"), agent.job_of("https://x.test/1"), label, ())
    assert (getattr(found, "text", None) == "California") is answered


@pytest.mark.parametrize("label", ["Which U.S. state were you born in?", "Which U.S. states can you not travel to?",
                                   "In which U.S. state is this job based?"])
def test_another_state_question_is_not_the_one_asked(label):
    assert meanings.guard(field(label), Meaning("state")).meaning == "unknown"
