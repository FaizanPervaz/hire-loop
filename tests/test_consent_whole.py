"""A box is ticked without a person only when the whole of its text is understood."""

import pytest

from hireloop import meanings
from hireloop.text import normalise
from hireloop.types import Field, Meaning, Option

# The plain form of Pinterest's box. The real one is about demographic data: test_consent_special (super, 04:32).
PINTEREST = ("By checking this box, I consent to Pinterest collecting, storing, and processing "
             "my personal data for this application.*")
PLAIN = "I have read the Privacy Policy."
TRUTH = "I certify that the information I have given is true, accurate and complete."
QA2 = [
    "I agree to the privacy policy and to stay in touch",
    "I agree to the privacy policy and to be contacted about other jobs",
    "I agree to the privacy policy and to keep my application on file for two years",
    "I agree to the privacy policy and to a drug test",
    "I consent to drug testing and to the privacy policy",
    "I agree to the privacy policy and the terms of the non-disclosure agreement",
    "I agree to the privacy policy and authorize a reference check and criminal history search",
]
EXTRA = [
    "I also agree to stay in touch.", "I agree to a drug test.", "I will sign an NDA.",
    "I authorize a criminal history search.", "I will relocate.", "My application may be kept for two years.",
]


def box(label, control="checkbox", help="", options=()):
    return Field(key=normalise(label, "Pinterest"), label=label, control=control, help=help,
                 options=tuple(Option(o) for o in options))


def ticked(field, name):
    """Whether rules, an AI reading or a saved meaning could tick this box."""
    reading = Meaning(name, polarity="positive")
    ruled = meanings.understand(field, "Pinterest").meaning == name
    by_guard = meanings.guard(field, reading) != meanings.UNKNOWN
    assert by_guard == meanings.ai_may_agree(field, reading), "one check for every source"
    assert by_guard or not ruled
    return by_guard


@pytest.mark.parametrize("label", QA2 + [f"{PLAIN} {extra}" for extra in QA2 + EXTRA])
def test_a_box_with_anything_more_than_a_privacy_notice_is_never_ticked(label):
    for name in ("privacy_ack", "truth_certification"):
        assert not ticked(box(label), name)
    assert meanings.propose(box(label), "Pinterest") == []


@pytest.mark.parametrize("extra", EXTRA)
def test_a_truth_statement_with_anything_more_is_never_ticked(extra):
    assert not ticked(box(f"{TRUTH} {extra}"), "truth_certification")


@pytest.mark.parametrize("name,label", [
    ("privacy_ack", PINTEREST),
    ("privacy_ack", PLAIN),
    ("privacy_ack", "I acknowledge and agree to Pinterest's Applicant Privacy Notice."),
    ("privacy_ack", "I have read and understood the Privacy Policy (pinterest.com/privacy)."),
    ("privacy_ack", "I consent to the processing of my personal data for the purpose of my application."),
    ("truth_certification", TRUTH),
])
def test_a_plain_notice_or_truth_statement_is_ticked(name, label):
    assert ticked(box(label), name)
    assert meanings.understand(box(label), "Pinterest").meaning == name


@pytest.mark.parametrize("field", [
    box(""), box("  "), box("*"),
    box(PLAIN, help="You also agree to a drug test."),
    box("Privacy Policy", "checkbox_group", options=["I agree to the privacy policy and to a drug test"]),
    box("Privacy Policy", "select", options=["I agree and may be contacted later", "No"]),
], ids=["empty", "blank", "star", "help", "option", "choice"])
def test_empty_text_or_an_ask_in_help_or_option_is_never_ticked(field):
    assert not ticked(field, "privacy_ack")


def test_a_plain_option_under_a_privacy_heading_is_understood():
    field = box("Privacy Policy", "select", options=["I acknowledge", "No"])
    assert ticked(field, "privacy_ack")


@pytest.mark.parametrize("name", ["at_least_18", "willing_onsite", "current_title"])
def test_a_single_box_is_ticked_for_no_other_kind_of_meaning(name):
    assert meanings.guard(box("I am happy to"), Meaning(name, polarity="positive")) == meanings.UNKNOWN


@pytest.mark.parametrize("field", [
    box(PLAIN, help="You also agree to relocate."),
    box("Privacy Policy", "select", options=["I agree and will relocate", "No"]),
    box("Privacy Policy", "checkbox_group", options=["I agree to the privacy policy and to relocate"]),
], ids=["help", "choice", "option"])
def test_help_and_options_are_read_even_without_a_refused_word(field):
    assert not ticked(field, "privacy_ack")


def test_the_refused_words_stand_even_if_a_clause_were_too_wide(monkeypatch):
    monkeypatch.setitem(meanings._CONSENT_CLAUSES, "privacy_ack", [r".+"])
    assert meanings.consent_understood(box("I agree to the privacy policy"), "privacy_ack")
    assert not meanings.consent_understood(box("I agree to the privacy policy and a drug test"), "privacy_ack")


def test_for_this_application_is_a_plain_purpose_and_a_wider_one_is_not():
    assert ticked(box("I consent to the processing of my data for this application."), "privacy_ack")
    assert not ticked(box("I consent to the processing of my data for this application and others."), "privacy_ack")
    assert not ticked(box("I consent to the processing of my data for research."), "privacy_ack")


def test_applicant_and_candidate_names_one_policy():
    assert ticked(box("Read our Applicant and Candidate Privacy Policy."), "privacy_ack")
    for label in ("Read our Privacy Policy and Candidate Terms.", "Read our Applicant and Drug Privacy Policy."):
        assert not ticked(box(label), "privacy_ack")


@pytest.mark.parametrize("label", [
    "I have read the Acme Candidate Privacy Notice.",
    "I have reviewed Northwind's Privacy Statement.",
    "I acknowledge that my personal data will be processed for the purpose of this job application.",
    "I understand that my personal information may be processed in connection with my application.",
    "By checking this box, I agree to Acme processing my personal data in connection with my application, as "
    "described in the Privacy Policy (link).",
    "I consent to Northwind processing my data for this application in accordance with the Northwind Privacy Notice.",
])
def test_ordinary_privacy_notices_that_name_a_company_are_ticked(label):
    assert ticked(box(label), "privacy_ack")


@pytest.mark.parametrize("label", [
    "I have read the Drug Privacy Policy.",
    "I have read the Terms and Privacy Policy.",
    "I agree to anyone processing my personal data in connection with my application.",
    "I agree to Acme selling my personal data in connection with my application.",
    "I agree to Acme processing my personal data.",
    "I acknowledge that my personal data will be processed for the purpose of this job application and research.",
    "I acknowledge that my personal data will be processed for any purpose.",
    "I agree to Acme processing my personal data in connection with my application, as described in the Terms.",
])
def test_a_name_or_a_purpose_cannot_smuggle_in_more(label):
    assert not ticked(box(label), "privacy_ack")
