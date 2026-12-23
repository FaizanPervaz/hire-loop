"""Patterns are data that must prove themselves; legal wording never reaches them."""

import pytest

from experiments import patterns as p

RELOCATE = {"meaning": "willing_to_relocate", "all": [["relocat*"], ["willing", "open"]], "none": ["visa"], "max_words": 20}
OFFICE = {"meaning": "willing_onsite", "all": [["office"]], "none": [], "max_words": 20}


def row(label, meaning, company="acme", **parts):
    return {"company": company, "label": label, "required": True,
            "record": {"meaning": meaning, "country": None, "when": None, "polarity": None, "employer": None} | parts}


def test_every_group_is_needed_and_none_blocks():
    assert p.matches(RELOCATE, "are you willing to relocate")
    assert not p.matches(RELOCATE, "did you relocate")
    assert not p.matches(RELOCATE, "are you willing to relocate on a visa")
    assert not p.matches(RELOCATE | {"max_words": 3}, "are you willing to relocate")


def test_a_phrase_matches_whole_words_and_is_never_a_regex():
    assert not p.matches(OFFICE, "are you an officer")
    assert not p.matches(OFFICE | {"all": [[".*"]]}, "anything")
    assert not p.matches(OFFICE | {"all": [["*"]]}, "anything")


@pytest.mark.parametrize("text", [
    "are you legally able to work in our office", "do you consent to work in the office",
    "are you not willing to work in the office", "do you need a visa to work in the office",
    "are you authorised to work in the office"])
def test_legal_consent_and_reversed_wording_is_kept_out(text):
    assert p.read([OFFICE], text) is None
    assert p.read([OFFICE], "can you work in the office") == "willing_onsite"


def test_two_meanings_are_none():
    text = "are you willing to relocate near our office"
    assert p.read([RELOCATE], text) and p.read([OFFICE], text)
    assert p.read([RELOCATE, OFFICE], text) is None


def test_only_proven_patterns_are_kept():
    data = p.prepare([row("Can you come to the office?", "willing_onsite", polarity="positive"),
                      row("Would you be willing to relocate?", "custom")])
    judged = p.judge([RELOCATE, OFFICE, OFFICE | {"all": [["zebra"]]}], data)
    assert [(x["correct"], x["wrong"]) for x in judged] == [(0, 1), (1, 0), (0, 0)]
    assert [x["meaning"] for x in p.proven(judged)] == ["willing_onsite"]


def test_a_differing_part_is_wrong():
    assert not p.right("prior_employment", row("x", "prior_employment", when="past", polarity="positive", employer="other"))
    assert p.right("prior_employment", row("x", "prior_employment", when="past", polarity="positive", employer="this"))


def test_no_legal_consent_or_custom_meaning_is_offered():
    assert {p.KINDS[name] for name in p.ABOUT} <= {"contact", "document", "work", "logistics", "essay"}
