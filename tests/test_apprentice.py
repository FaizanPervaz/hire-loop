"""The apprentice refuses what it must never decide, and its threshold comes from calibration."""

import pytest

from experiments import apprentice as a


@pytest.mark.parametrize("key, meaning", [
    ("do you need sponsorship", "needs_sponsorship"), ("what is your gender", "gender"),
    ("do you agree to our privacy policy", "privacy_ack"), ("what is your favourite tool", "custom"),
    ("are you legally able to start", "start_date"), ("which country do you live in", "state"),
    ("which state do you live in", "country_of_residence"), ("have you worked at acme before", "prior_employment"),
    ("have you never worked at {company}", "prior_employment"), ("anything", "not a meaning")])
def test_never_answers(key, meaning):
    assert a.answer(key, meaning, 1.0, 0.0) is None


def test_answers_when_sure_with_all_five_parts():
    key = "have you worked at {company} before"
    assert a.answer(key, "prior_employment", 0.9, 0.8) == {
        "meaning": "prior_employment", "country": None, "when": "past", "polarity": "positive", "employer": "this"}
    assert a.answer(key, "prior_employment", 0.7, 0.8) is None


def test_missing_or_repeated_numbers_give_no_label():
    items = [{"i": 1, "m": "github", "s": "plain"}, {"i": 2, "m": "github", "s": "plain"},
             {"i": 2, "m": "website", "s": "plain"}, {"i": 9, "m": "github", "s": "plain"}]
    assert a.read_labels(["x", "y", "z"], {"labels": items}) == {"x": ("github", "plain")}


def test_threshold_stops_before_the_first_mistake_that_costs_too_much():
    truth = {"github one": ("github", "plain"), "github two": ("github", "plain"), "my page": ("website", "plain")}
    found = [("github one", "github", 0.9), ("github two", "github", 0.8), ("my page", "github", 0.7)]
    assert a.fix_threshold(found, truth) == (0.8, 2, 0)
    assert a.fix_threshold([], truth) == (None, 0, 0)


def test_a_name_outside_the_lists_spoils_only_itself():
    items = [{"i": 1, "m": "nonsense", "s": "plain"}, {"i": 2, "m": "unknown", "s": "plain"}, {"i": 3, "m": "github", "s": "odd"}]
    reply = {"labels": items}
    assert a.ai._matches(reply, a.SCHEMA)
    assert a.read_labels(["x", "y", "z"], reply) == {"y": ("unknown", "plain")}


def test_the_employer_is_written_in_braces_from_either_name():
    row = {"label": "Have you worked at Acme Robotics before?", "company": "acmebots", "name": "Acme Robotics"}
    assert a.key_of(row) == "have you worked at {company} before"
    assert a.key_of(row | {"label": "Have you worked at acmebots before?"}) == "have you worked at {company} before"
    assert a.key_of({"label": "Have you worked at Figma before?", "company": "figma"}) == "have you worked at {company} before"
