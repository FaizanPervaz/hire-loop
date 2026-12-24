"""No detail of the applicant goes to the AI with a question (ini-51r.43, condition 5)."""

from types import SimpleNamespace

import pytest

from hireloop import ai, private
from hireloop.runlog import RunLog

PERSON = SimpleNamespace(facts={
    "first_name": "Robin", "last_name": "Zyxwell", "email": "robin.z@example.com", "phone": "+1 415 555 0188",
    "street": "42 Orchard Lane", "linkedin": "https://linkedin.example/in/robinz", "city": "Austin",
}, answer_book={"q|acme": "because of my grandmother"})


@pytest.mark.parametrize("text, field", [
    ("Is Robin your name?", "first_name"), ("ZYXWELL family", "last_name"), ("Zyx\nwell", "last_name"),
    ("mail robin.z@example.com now", "email"), ("call (415) 555-0188", "phone"), ("555 0188", "phone"),
    ("42  orchard\nlane", "street"), ("see https://linkedin.example/in/robinz", "linkedin"),
    ("Because of my Grandmother", "saved answer"),
])
def test_each_kind_of_detail_is_found_and_only_its_field_is_named(text, field):
    assert field in private.find(text, private.values(PERSON))


def test_ordinary_questions_pass():
    assert private.find("Do you live in Austin? Robinson road. LinkedIn profile", private.values(PERSON)) == []


@pytest.mark.parametrize("purpose", ["understand", "layout", "custom"])
def test_a_call_holding_a_detail_is_not_sent_and_its_value_is_not_logged(tmp_path, monkeypatch, purpose):
    def never(*args, **kwargs):
        raise AssertionError("sent")

    monkeypatch.setattr(ai, "_ask_cli", never)
    log = RunLog(tmp_path, site="greenhouse", company="acme")
    log.private = private.values(PERSON)
    with pytest.raises(ai.AIError) as refused:
        ai.ask(purpose=purpose, system="s", prompt="Hello Robin", schema={"type": "object"}, log=log)
    assert refused.value.kind == "private"
    written = log.path.read_text(encoding="utf-8")
    assert "first_name" in written and "Robin" not in written


def test_reading_the_cv_may_carry_them(tmp_path, monkeypatch):
    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", lambda *a, **k: ai._Result(tokens=dict.fromkeys(ai.TOKEN_FIELDS, 1), reply="{}"))
    log = RunLog(tmp_path, site="cv", company="cv")
    log.private = private.values(PERSON)
    assert ai.ask(purpose="cv", system="s", prompt="Robin Zyxwell", schema={"type": "object"}, log=log) == {}


@pytest.mark.parametrize("text, found", [
    ("Will you need sponsorship?", False), ("Name. Will you relocate?", False), ("When will you start?", False),
    ("References for Will Turner", True), ("we met Will last year", True), ("TURNER", True),
])
def test_a_name_that_is_also_a_word_does_not_stop_ordinary_questions(text, found):
    person = SimpleNamespace(facts={"first_name": "Will", "last_name": "Turner"}, answer_book={})
    assert bool(private.find(text, private.values(person))) is found
