"""An AI reading ticks a box only when the box's own text says what it is."""

import pytest

from hireloop import meanings
from hireloop.text import normalise
from hireloop.types import Field, Meaning

# The plain form of Pinterest's box. The real one is about demographic data: test_consent_special (super, 04:32).
PINTEREST = ("By checking this box, I consent to Pinterest collecting, storing, and processing "
             "my personal data for this application.*")


def box(label, control="checkbox"):
    return Field(key=normalise(label, "Pinterest"), label=label, control=control)


def agree(meaning):
    return Meaning(meaning, polarity="positive")


@pytest.mark.parametrize("meaning,label", [
    ("privacy_ack", PINTEREST),
    ("privacy_ack", "I have read the Privacy Policy."),
    ("truth_certification", "I certify that the information I have given is true and accurate."),
])
def test_a_box_that_says_what_it_is_may_be_ticked(meaning, label):
    assert meanings.ai_may_agree(box(label), agree(meaning))


@pytest.mark.parametrize("words", [
    "arbitration", "waive my rights", "a background check", "a credit check", "a non-compete", "marketing",
    "promotional offers", "messages", "texts", "SMS", "sharing with partners", "third parties",
    "our talent community", "future opportunities", "an AI tool", "being recorded",
])
def test_each_refused_word_stops_the_tick_even_beside_privacy_words(words):
    label = f"I agree to the Privacy Policy and to {words}."
    assert not meanings.ai_may_agree(box(label), agree("privacy_ack"))


@pytest.mark.parametrize("meaning,label", [
    ("privacy_ack", "I agree."),
    ("privacy_ack", ""),
    ("truth_certification", "I accept the terms."),
    ("arbitration_agreement", "I have read the Privacy Policy."),
    ("marketing_opt_in", "I have read the Privacy Policy."),
    ("at_least_18", "I have read the Privacy Policy."),
    ("unknown", PINTEREST),
])
def test_anything_else_is_not_ticked_on_the_ais_word(meaning, label):
    assert not meanings.ai_may_agree(box(label), agree(meaning))


def test_under_eighteen_is_never_read_as_at_least_eighteen():
    field = box("Are you under 18?", "select")
    assert meanings.guard(field, agree("at_least_18")) == meanings.UNKNOWN
    assert meanings.guard(box("Are you at least 18?", "select"), agree("at_least_18")) != meanings.UNKNOWN


def test_a_consent_box_that_says_what_it_is_needs_no_ai():
    assert meanings.propose(box(PINTEREST), "Pinterest") == [Meaning("privacy_ack", polarity="positive")]
    assert meanings.propose(box("I consent to arbitration and data processing of my privacy."), "Acme") == []
