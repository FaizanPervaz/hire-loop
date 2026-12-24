"""A question about where the person lives is not barred by the words about the job it is made of."""

import json

import pytest

from hireloop import meanings, proof
from hireloop.app import home, view
from hireloop.types import Field, Meaning
from tests import test_proof_run as run_test
from tests.test_real_person import ROOT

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


def test_a_skill_question_stays_barred_by_the_words_about_the_job():
    assert read_as("Have you led a team of Python developers?", "has_skill") == "unknown"


@pytest.mark.parametrize("asked", [
    "Can you work from our Athens office three days a week?", "Would you come to our office in Athens?",
    "Are you happy to travel to Athens?", "Do you plan to be in Athens?", "Do you prefer our Athens office?",
])
def test_a_misread_question_that_asks_more_than_where_the_person_lives_is_not_answered(asked):
    assert proof.located(DETAIL, asked, {"city": "Lahore", "country_of_residence": "PK"}) is None


def test_two_places_surely_elsewhere_are_a_no():
    detail = {"places": [{"name": "Athens", "country": "GR"}, {"name": "Berlin", "country": "DE"}], "more": []}
    assert proof.located(detail, "Are you based in Athens or Berlin?",
                         {"city": "Lahore", "country_of_residence": "PK"}) == "no"


@pytest.mark.parametrize("asked, expected", [
    ("Are you based near our office in Portland, Maine?", None), ("Are you based in Portland (ME)?", None),
    ("Are you based in Portland, Oregon?", "yes"), ("Are you based in Portland?", "yes"),
    ("Are you based in Portland, United States?", "yes"),
])
def test_the_persons_city_with_another_region_behind_it_is_left_open(asked, expected):
    detail = {"places": [{"name": "Portland", "country": "US"}], "more": []}
    facts = {"city": "Portland", "country_of_residence": "US", "state": "Oregon"}
    assert proof.located(detail, asked, facts) == expected


@pytest.mark.parametrize("state", ["California", "CA"])
@pytest.mark.parametrize("asked", ["Are you based in San Francisco, CA?", "Are you based in San Francisco (California)?"])
def test_a_state_in_letters_or_by_name_is_the_persons(state, asked):
    detail = {"places": [{"name": "San Francisco", "country": "US"}], "more": []}
    facts = {"city": "San Francisco", "country_of_residence": "US", "state": state}
    assert proof.located(detail, asked, facts) == "yes"


def test_the_athens_box_says_no_on_the_first_visit_and_the_second_without_a_new_call(tmp_path, monkeypatch):
    monkeypatch.setattr(run_test, "ASKED", {ATHENS: ("located_in", DETAIL)})
    monkeypatch.setattr(run_test, "FORM", f"<form><label>{ATHENS}<textarea required></textarea></label>"
                                          "<button>Submit application</button></form>")
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"] |= {"city": "Lahore", "country_of_residence": "PK"}
    home.save_profile(folder, data)
    calls = []
    run_test.stand_in(monkeypatch, calls)
    for expected_calls in (["understand"], []):
        calls.clear()
        lines, _ = run_test.apply(folder)
        assert [f["value"] for f in view.summary(lines)["filled"]] == ["No"] and calls == expected_calls
