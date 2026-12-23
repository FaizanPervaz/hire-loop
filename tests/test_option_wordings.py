"""Ordinary option wordings are matched without an AI call, and nothing near them is (ini-51r.40 item 1)."""

from pathlib import Path

import pytest

from hireloop import agent
from hireloop.types import Answer, Field, Job, Meaning, Option

ROOT = Path(__file__).resolve().parents[1]
JOB = Job(url="u", site_type="greenhouse", company="acme", job_id="1", country="US", company_name="Acme")


def chosen(meaning, answer, *labels, method="rule", polarity=None):
    run = agent.Run.__new__(agent.Run)
    run.profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    run.snap = None
    field = Field(key="q", label="q", control="combobox", options=tuple(Option(label) for label in labels))
    found = run.choose(JOB, field, Meaning(meaning, polarity=polarity), Answer(answer, answer), {}, method)
    return found and found.label


@pytest.mark.parametrize("label", ["United States of America", "USA", "United States"])
def test_the_united_states_under_its_other_names(label):
    assert chosen("country_of_residence", "US", "Canada", label) == label


def test_a_us_state_written_with_its_country():
    assert chosen("state", "California", "(CA) Ontario", "(US) California", "(US) Colorado") == "(US) California"
    assert chosen("state", "California", "(MX) California", "(US) Colorado") is None


@pytest.mark.parametrize("label", ["Acknowledge", "I acknowledge", "Confirm", "I understand", "I agree"])
def test_a_lone_privacy_button_is_pressed_once_a_rule_read_the_question(label):
    assert chosen("privacy_ack", "yes", label, polarity="positive") == label


@pytest.mark.parametrize("meaning,labels,method", [
    ("privacy_ack", ["Acknowledge"], "ai"),
    ("privacy_ack", ["Acknowledge", "Decline to say more"], "rule"),
    ("arbitration_agreement", ["Acknowledge"], "rule"),
])
def test_no_other_lone_button_is_pressed(meaning, labels, method):
    assert chosen(meaning, "yes", *labels, method=method, polarity="positive") is None


def test_never_worked_here_is_the_no():
    options = ("I currently work at Acme", "I previously worked at Acme", "I have never worked at Acme")
    assert chosen("prior_employment", "no", *options, polarity="positive") == "I have never worked at Acme"


@pytest.mark.parametrize("label", ["I have never worked at Globex", "I have never worked at Acme as a contractor"])
def test_a_longer_or_other_never_is_not_the_no(label):
    assert chosen("prior_employment", "no", "I previously worked at Acme", label, polarity="positive") is None


@pytest.mark.parametrize("label", ["I agree to arbitration", "I agree and want marketing emails"])
def test_a_dropdown_offering_more_than_privacy_is_refused_by_the_guard(label):
    field = Field(key="privacy policy", label="Privacy Policy", control="combobox", options=(Option(label),))
    assert agent.meanings.guard(field, Meaning("privacy_ack", polarity="positive")) == agent.meanings.UNKNOWN
