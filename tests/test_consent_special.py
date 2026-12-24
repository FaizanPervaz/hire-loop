"""A consent that names a special kind of data is the person's own, never a plain privacy notice (super 04:32)."""

import pytest

from hireloop import meanings
from hireloop.text import normalise
from hireloop.types import Field, Meaning

PINTEREST = ("By checking this box, I consent to Acme collecting, storing, and processing my responses to the "
             "demographic data surveys above.")


def box(label, required=False):
    return Field(key=normalise(label, "Acme"), label=label, control="checkbox", required=required)


def ticks(label, required=False):
    proposed = Meaning("privacy_ack", polarity="positive")
    return meanings.guard(box(label, required), proposed) != meanings.UNKNOWN


@pytest.mark.parametrize("label", [
    PINTEREST, PINTEREST.replace("demographic data surveys above", "self-identification answers"),
    "I consent to the processing of my demographic data for this application",
    "I consent to the processing of my health data for this application",
    "I consent to the processing of my disability data for this application",
    "I consent to the processing of my sensitive personal data for this application",
    "I consent to the processing of special categories of personal data for this application",
    "I agree that my race and ethnicity data is processed for this application",
    "I consent to the processing of my biometric data for this application",
])
@pytest.mark.parametrize("required", [False, True])
def test_a_consent_about_a_special_kind_of_data_is_not_ticked(label, required):
    assert not ticks(label, required)


@pytest.mark.parametrize("label", [
    "I consent to the processing of my data for this application",
    "I consent to the processing of my personal data for this application",
    PINTEREST.replace("my responses to the demographic data surveys above", "my personal data for this application"),
])
def test_a_plain_privacy_notice_still_is(label):
    assert ticks(label)
