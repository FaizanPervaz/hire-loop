"""A question about a place or a skill is not barred by the words about the job it is made of."""

import pytest

from hireloop import meanings, proof
from hireloop.types import Field, Meaning

ATHENS = "*This is a hybrid role for our office in Athens. Are you currently based in this location?"
DETAIL = {"places": [{"name": "Athens", "country": "GR"}], "more": []}


def read_as(label, meaning="located_in"):
    field = Field(key="q", label=label, control="textarea", required=True)
    return meanings.guard(field, Meaning(meaning, None, "now", "positive", None)).meaning


def test_the_athens_question_keeps_its_reading_and_is_a_no_from_lahore():
    assert read_as(ATHENS) == "located_in"
    assert proof.located(DETAIL, ATHENS, {"city": "Lahore", "country_of_residence": "PK"}) == "no"


@pytest.mark.parametrize("label", [
    "Are you authorized to work in this location?", "If yes, are you based in this location?",
    "Does the salary for this role in Athens suit you?", "Are you a citizen based near our office?",
    "Did you use AI for this job application?", "Are you based in the location above?",
])
def test_law_the_person_pay_ai_and_other_questions_still_bar_it(label):
    assert read_as(label) == "unknown" and read_as(label, "has_skill") == "unknown"
