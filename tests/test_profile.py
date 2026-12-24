"""Profile loading and answers computed from facts."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from hireloop.profile import MissingFact, load
from hireloop.types import Answer, Job, Meaning

ROOT = Path(__file__).resolve().parents[1]
JOB = Job("https://example.com/1", "greenhouse", "acme", "1", "US")
NOWHERE = Job("https://example.com/1", "greenhouse", "acme", "1", None)


def profile(tmp_path, **parts):
    data = {"schema": 1, "id": "t", "fictional": True, "facts": {}, "work_status": {},
            "consents": {}, "answer_book": {}} | parts
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return load(path)


def status(authorized=True, now=False, future=False):
    return {"US": {"authorized": authorized, "needs_sponsorship_now": now, "needs_sponsorship_future": future}}


def m(name, country="JOB", when="now", polarity="positive", employer=None):
    return Meaning(name, country, when, polarity, employer)


def test_the_shipped_profile_is_fictional_and_its_resume_exists():
    p = load(ROOT / "profiles" / "test.json")
    assert p.facts["email"].endswith("@example.com")
    assert " 555 01" in p.facts["phone"]
    assert (ROOT / p.facts["resume"]).read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("change", [{"fictional": False}, {"fictional": "true"}, {"fictional": None}, {"schema": 2}])
def test_load_refuses(tmp_path, change):
    with pytest.raises(ValueError):
        profile(tmp_path, **change)


def test_work_authorization_and_polarity(tmp_path):
    p = profile(tmp_path, work_status=status())
    assert p.answer(m("work_authorized"), JOB) == Answer("yes", "Yes")
    assert p.answer(m("work_authorized", "US", polarity="negative"), JOB) == Answer("no", "No")


@pytest.mark.parametrize("now,future,when,expected", [
    (False, True, "now", "no"), (False, True, "future", "yes"), (False, True, "now_or_future", "yes"),
    (False, False, "now_or_future", "no"), (True, False, "now_or_future", "yes"),
])
def test_sponsorship_by_time(tmp_path, now, future, when, expected):
    p = profile(tmp_path, work_status=status(now=now, future=future))
    assert p.answer(m("needs_sponsorship", when=when), JOB).canonical == expected


def test_combined_question_needs_both_halves(tmp_path):
    combined = m("authorized_without_sponsorship", when="now_or_future")
    assert profile(tmp_path, work_status=status()).answer(combined, JOB).canonical == "yes"
    assert profile(tmp_path, work_status=status(future=True)).answer(combined, JOB).canonical == "no"
    half = {"US": {"authorized": True}}
    assert isinstance(profile(tmp_path, work_status=half).answer(combined, JOB), MissingFact)


@pytest.mark.parametrize("meaning,job", [
    (m("work_authorized"), NOWHERE),
    (m("work_authorized", "CA"), JOB),
    (m("work_authorized", "SELECTED"), JOB),
    (m("work_authorized", None), JOB),
    (m("work_authorized", when="future"), JOB),
    (m("work_authorized", when=None), JOB),
    (m("work_authorized", polarity=None), JOB),
    (m("needs_sponsorship", when="past"), JOB),
    (m("citizenship", "JOB"), JOB),
    (m("at_least_18", None, None), JOB),
    (m("unknown"), JOB),
    (m("custom"), JOB),
    (m("why_company", None, None, None), JOB),
    (m("gender", None, None, None), JOB),
    (m("privacy_ack", None, None), JOB),
])
def test_no_fact_is_missing_never_guessed(tmp_path, meaning, job):
    p = profile(tmp_path, work_status=status(), facts={"citizenship": "US"})
    assert isinstance(p.answer(meaning, job), MissingFact)


def test_false_is_an_answer(tmp_path):
    p = profile(tmp_path, facts={"noncompete": False}, consents={"marketing_opt_in": False})
    assert p.answer(m("noncompete", None, None, employer="other"), JOB).canonical == "no"
    assert p.answer(m("marketing_opt_in", None, None), JOB).canonical == "no"  # polarity positive


def test_a_fact_about_this_employer_does_not_answer_about_another(tmp_path):
    p = profile(tmp_path, facts={"prior_employment": False})
    named = replace(JOB, company_name="Acme")  # a company the posting names
    assert p.answer(m("prior_employment", None, "past", employer="this"), named).canonical == "no"
    assert isinstance(p.answer(m("prior_employment", None, "past", employer="this"), JOB), MissingFact)
    assert isinstance(p.answer(m("prior_employment", None, "past", employer="any"), JOB), MissingFact)


def test_text_facts_and_decline(tmp_path):
    p = profile(tmp_path, facts={"first_name": "Jordan", "gender": "decline"})
    assert p.answer(Meaning("first_name"), JOB) == Answer("Jordan", "Jordan")
    assert p.answer(Meaning("gender"), JOB).canonical == "decline"


def test_answer_book_is_per_company(tmp_path):
    p = profile(tmp_path, answer_book={"have you used {company}|acme": "No"})
    assert p.book_answer("have you used {company}", "acme") == Answer("no", "No")
    assert p.book_answer("have you used {company}", "other") is None


@pytest.mark.parametrize("facts,meaning", [
    ({"at_least_18": True}, m("at_least_18", None, None, polarity=None)),
    ({"citizenship": ["US"]}, m("citizenship", None, None)),
    ({"first_name": ""}, Meaning("first_name")),
    ({}, Meaning("first_name")),
])
def test_an_unusable_fact_is_missing(tmp_path, facts, meaning):
    assert isinstance(profile(tmp_path, facts=facts).answer(meaning, JOB), MissingFact)


@pytest.mark.parametrize("known,meaning", [
    ({"authorized": True, "needs_sponsorship_future": False}, m("needs_sponsorship", when="now_or_future")),
    ({"authorized": True}, m("needs_sponsorship")),
    ({"needs_sponsorship_now": False}, m("authorized_without_sponsorship")),
    ({}, m("work_authorized")),
])
def test_a_half_known_work_status_is_missing(tmp_path, known, meaning):
    assert isinstance(profile(tmp_path, work_status={"US": known}).answer(meaning, JOB), MissingFact)


@pytest.mark.parametrize("content", ["", "{}", "[1", None])
def test_load_refuses_an_empty_broken_or_absent_file(tmp_path, content):
    path = tmp_path / "p.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises((ValueError, OSError)):
        load(path)


def test_a_consent_without_polarity_is_not_answered(tmp_path):
    p = profile(tmp_path, consents={"marketing_opt_in": False})
    assert isinstance(p.answer(m("marketing_opt_in", None, None, polarity=None), JOB), MissingFact)


@pytest.mark.parametrize("meaning", [m("at_least_18", None, None, polarity="maybe"), m("work_authorized", polarity="")])
def test_a_polarity_that_is_neither_value_is_not_answered(tmp_path, meaning):
    p = profile(tmp_path, work_status=status(), facts={"at_least_18": True})
    assert isinstance(p.answer(meaning, JOB), MissingFact)


def test_a_skill_with_no_years_given_is_known_but_its_years_are_not():
    me = load(Path(__file__).resolve().parents[1] / "profiles" / "test.json")
    me = replace(me, skills=({"name": "Python", "years": None},))
    job = Job("u", "greenhouse", "acme", "1", "US", "Acme")
    assert me.answer(Meaning("skill_experience", polarity="positive"), job, "Do you have experience with Python?").text == "Yes"
    years = me.answer(Meaning("skill_years"), job, "How many years of Python experience do you have?")
    assert isinstance(years, MissingFact)


@pytest.mark.parametrize("country, expected", [("US", "yes"), ("PK", "yes"), ("CA", "no")])
def test_a_person_with_two_citizenships_is_a_citizen_of_both(tmp_path, country, expected):
    p = profile(tmp_path, facts={"citizenship": ["US", "PK"]})
    assert p.answer(m("citizenship", country, None), JOB).canonical == expected
