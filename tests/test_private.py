"""No detail of the applicant goes to the AI with a question (ini-51r.43, condition 5)."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from hireloop import agent, ai, private
from hireloop.runlog import RunLog
from hireloop.types import Field, Option

PERSON = SimpleNamespace(facts={
    "first_name": "Robin", "last_name": "Zyxwell", "email": "robin.z@example.com", "phone": "+1 415 555 0188",
    "street": "42 Orchard Lane", "linkedin": "https://linkedin.example/in/robinz", "city": "Austin",
}, answer_book={"q|acme": "because of my grandmother who ran a small shop",
                                    "when|acme": "Within 2 weeks"})


@pytest.mark.parametrize("text, field", [
    ("Is Robin your name?", "first_name"), ("ZYXWELL family", "last_name"), ("Zyx\nwell", "last_name"),
    ("mail robin.z@example.com now", "email"), ("call (415) 555-0188", "phone"), ("555 0188", "phone"),
    ("42  orchard\nlane", "street"), ("see https://linkedin.example/in/robinz", "linkedin"),
    ("Because of my Grandmother who ran a small shop", "saved answer"),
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


def test_a_plain_choice_saved_once_is_not_a_detail_of_the_person():
    """arch and super: after one saved "Within 2 weeks" no such question was asked or learned again."""
    assert private.find("When can you start? Within 2 weeks Within a month", private.values(PERSON)) == []


def agent_for(person):
    run = agent.Run.__new__(agent.Run)
    run.profile, run.real_person = person, True
    return run


def question(*options, label="When can you start?"):
    return Field(key="q", label=label, control="select", options=tuple(Option(o) for o in options))


def test_a_form_that_offers_a_saved_answer_is_still_asked_and_learned():
    long_choice = "Yes, I can start within two weeks of an offer being made to me"
    run = agent_for(SimpleNamespace(facts=PERSON.facts, answer_book={"a|acme": "Within 2 weeks", "b|acme": long_choice}))
    offered = question("Within 2 weeks", long_choice)
    assert not run.carries_applicant(offered) and run.may_learn(offered)


@pytest.mark.parametrize("field", [
    question("Robin Zyxwell", "Someone else"),
    question("Yes", "No", label="Last time you wrote: because of my grandmother who ran a small shop"),
])
def test_the_name_as_an_option_and_long_text_in_a_label_are_still_held_back(field):
    run = agent_for(PERSON)
    assert run.carries_applicant(field) and not run.may_learn(field)


COUNTRIES = ["Chad +235", "Georgia +995", "Jordan +962", "United States +1"] + [f"Zorpland {n} +{n}" for n in range(60)]


def test_a_name_that_is_also_a_country_in_a_long_list_does_not_hold_the_question_back():
    """Greenhouse's phone "Country" box held "Jordan +962": the list was taken to name the person."""
    person = SimpleNamespace(facts={"first_name": "Jordan", "last_name": "Sample"}, answer_book={})
    listed = question(*COUNTRIES, label="Country*")
    listed = replace(listed, options_complete=False)  # over 50 options: never sent to the AI
    run = agent_for(person)
    assert not run.carries_applicant(listed) and run.may_learn(listed)


def test_a_short_list_that_is_sent_is_still_searched():
    person = SimpleNamespace(facts={"first_name": "Jordan", "last_name": "Sample"}, answer_book={})
    assert agent_for(person).carries_applicant(question("Jordan Sample", "Someone else"))


def test_the_full_call_searches_only_what_it_sends(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(agent.ai, "ask", lambda **kwargs: sent.append(kwargs["prompt"]) or {"answers": []})
    run = agent_for(SimpleNamespace(facts={"first_name": "Jordan", "last_name": "Sample"}, answer_book={}))
    run.no_ai, run.person, run.log = False, None, RunLog(tmp_path, site="greenhouse", company="acme")
    run.log.private = private.values(run.profile)
    run.ask_ai([replace(question(*COUNTRIES, label="Country*"), options_complete=False)])
    assert len(sent) == 1 and "Country*" in sent[0] and "Jordan" not in sent[0]
