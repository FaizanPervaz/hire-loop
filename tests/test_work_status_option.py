"""A yes-or-no option with words after it is picked only when the whole option is true."""

import pytest

from hireloop import meanings
from hireloop.types import Answer, Field, Option

YES, NO = Answer("yes", "Yes"), Answer("no", "No")
NONE_NEEDED = {"authorized": True, "needs_sponsorship_now": False, "needs_sponsorship_future": False}
LATER = {"authorized": True, "needs_sponsorship_now": False, "needs_sponsorship_future": True}
DATADOG = ("Yes, no restriction.", "Yes, but I will need sponsorship in the future.",
           "No, I need sponsorship now.")


def picked(answer, options, status=NONE_NEEDED):
    field = Field(key="k", label="Are you authorized to work in the US?", control="select",
                  options=tuple(Option(o) for o in options))
    option = meanings.work_status_option(field, answer, status)
    return option and option.label


def test_the_three_datadog_options_give_the_one_true_option():
    assert picked(YES, DATADOG) == DATADOG[0]
    assert picked(YES, DATADOG, LATER) == DATADOG[1]


@pytest.mark.parametrize("option", [
    "Yes, but I will need sponsorship in the future.", "Yes, with sponsorship", "Yes, I require sponsorship",
    "Yes, I need sponsorship now",
])
def test_a_lone_yes_that_claims_a_need_for_sponsorship_is_not_picked(option):
    assert picked(YES, [option, "No"]) is None


@pytest.mark.parametrize("options,expected", [
    (["Yes", "No"], "Yes"),
    (["Yes.", "No."], "Yes."),
    (["Yes, I do not need sponsorship", "No"], "Yes, I do not need sponsorship"),
    (["Yes, I don't require sponsorship now or in the future", "No"],
     "Yes, I don't require sponsorship now or in the future"),
    (["Yes - I am authorized to work", "No"], "Yes - I am authorized to work"),
])
def test_wholly_true_options(options, expected):
    assert picked(YES, options) == expected


@pytest.mark.parametrize("options", [
    ["Yes, on a student visa", "No"],
    ["Yes", "Yes, on a student visa"],
    ["Yes, no restriction", "Yes, I do not need sponsorship"],
    ["Yes, I am authorized to work in Canada", "No"],
    ["Yes, I am not authorized to work", "No"],
    ["Yesterday", "Nope"],
    [],
])
def test_anything_not_understood_or_not_single_stops(options):
    assert picked(YES, options) is None


def test_the_no_side_is_checked_the_same_way():
    assert picked(NO, ["Yes", "No, I do not need sponsorship"]) == "No, I do not need sponsorship"
    assert picked(NO, ["Yes", "No, I need sponsorship now."]) is None


@pytest.mark.parametrize("status", [
    {}, {"authorized": True}, {"authorized": None, "needs_sponsorship_now": False, "needs_sponsorship_future": False},
])
def test_an_unknown_status_stops_on_a_qualified_option(status):
    assert picked(YES, ["Yes, no restriction", "No"], status) is None


def test_an_answer_that_is_not_yes_or_no_stops():
    assert picked(Answer("US", "United States"), ["Yes", "No"]) is None


@pytest.mark.parametrize("option", ["Yes, I require sponsorship", "Yes, I need sponsorship", "Yes, with sponsorship"])
def test_a_present_tense_need_is_false_for_someone_who_needs_it_only_later(option):
    assert picked(YES, [option, "No"], LATER) is None


def test_a_future_tense_need_is_true_for_someone_who_needs_it_later():
    assert picked(YES, ["Yes, I will require sponsorship", "No"], LATER) == "Yes, I will require sponsorship"


AIRBNB_YES = "Yes, I am currently legally authorized to work in the country where the job is located."
AIRBNB_NO = ("No, I do not and will not require immigration sponsorship to legally work in the country where the "
             "job is located.")


def test_the_airbnb_options_are_understood():
    assert picked(YES, [AIRBNB_YES, "No"]) == AIRBNB_YES
    assert picked(NO, ["Yes", AIRBNB_NO]) == AIRBNB_NO


def test_the_airbnb_options_are_not_picked_when_false():
    assert picked(NO, ["Yes", AIRBNB_NO], LATER) is None
    assert picked(YES, [AIRBNB_YES, "No"], NONE_NEEDED | {"authorized": False}) is None


@pytest.mark.parametrize("option", [
    "Yes, I am currently legally authorized to work in the country where I live.",
    "No, I do not and will not require immigration sponsorship to legally work in Canada.",
])
def test_another_place_than_the_jobs_is_not_understood(option):
    assert picked(Answer(option.split(",")[0].lower(), ""), [option]) is None


def test_without_sponsorship_is_false_for_someone_not_authorized():
    assert picked(YES, ["Yes, without sponsorship", "No"], NONE_NEEDED | {"authorized": False}) is None
    assert picked(YES, ["Yes, without sponsorship", "No"]) == "Yes, without sponsorship"
