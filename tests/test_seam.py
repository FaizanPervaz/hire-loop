"""The helpers of systemdesign section 10."""

import pytest

from hireloop import meanings
from hireloop.text import refers_back
from hireloop.types import Answer, Field, Option


def choices(*labels):
    return Field(key="k", label="k", control="combobox", options=tuple(Option(label) for label in labels))


def test_pick_takes_exactly_one_option():
    yes = Answer("yes", "Yes")
    assert meanings.pick(choices("Yes", "No"), yes).label == "Yes"
    saved = {"i am authorized": "yes", "i am not": "no"}
    assert meanings.pick(choices("I am authorized", "I am not"), yes, saved).label == "I am authorized"


@pytest.mark.parametrize("field,answer,saved", [
    (choices("Yeah", "Nope"), Answer("yes", "Yes"), None),
    (choices("Yes", "Yes, with sponsorship"), Answer("yes", "Yes"), {"yes with sponsorship": "yes"}),
    (choices(), Answer("yes", "Yes"), None),
    (choices("", "No"), Answer("", ""), None),
], ids=["none fits", "two fit", "no options", "empty answer"])
def test_pick_never_takes_the_nearest(field, answer, saved):
    assert meanings.pick(field, answer, saved) is None


@pytest.mark.parametrize("label", ["If yes, explain", "If so, which?", "See above", "In your previous response",
                                   "the countries you selected"])
def test_labels_that_refer_back(label):
    assert refers_back(label)
    assert not refers_back("Are you authorized to work?")


def test_the_version_is_a_digest_of_the_rules():
    assert meanings.VERSION.startswith("sha256:") and len(meanings.VERSION) == 71
