"""The compact call: what reaches the AI, what its number may become."""

import json

import pytest

from hireloop import ai, meanings, tiny
from hireloop.runlog import RunLog
from hireloop.types import Field, Meaning, Option


def field(label, *options, required=True, control=None):
    return Field(key=label, label=label, control=control or ("select" if options else "text"), section="",
                 required=required, options=tuple(Option(o) for o in options), options_complete=True,
                 locators=(), frame=())


@pytest.fixture
def log(tmp_path):
    return RunLog(tmp_path, site="greenhouse", company="acme")


def script(monkeypatch, pick):
    """Stand in for the CLI: ``pick`` gets the parsed prompt and returns the numbers."""
    seen = []

    def cli(system, prompt, timeout_s, lean=True):
        seen.append(json.loads(prompt))
        return ai._Result(tokens=dict.fromkeys(ai.TOKEN_FIELDS, 1), cost=0.0,
                          reply=json.dumps({"a": pick(json.loads(prompt))}))

    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", cli)
    return seen


def choose(name):
    return lambda items: [choices.index(name.replace("_", " ")) + 1 for _, choices in items]


def test_one_call_names_all_required_questions_and_code_sets_the_rest(monkeypatch, log):
    seen = script(monkeypatch, lambda items: [items[0][1].index("prior employment") + 1,
                                              items[1][1].index("willing to relocate") + 1])
    fields = [field("Have you previously been employed by Acme or its affiliates?", "Yes", "No"),
              field("Would you be willing to relocate for this role?", "Yes", "No"),
              field("Anything else you would like to add?", required=False)]
    found = tiny.read(fields, "Acme", log)
    assert found[0] == (Meaning("prior_employment", None, "past", "positive", "this"), "meaning")
    assert found[1] == (Meaning("willing_to_relocate", polarity="positive"), "meaning")
    assert found[2] == (meanings.UNKNOWN, "optional")
    assert len(seen) == 1 and [q for q, _ in seen[0]] == [f.label for f in fields[:2]]
    # A yes/no question may also be named one of the kinds that a full reading then splits up; never a skill meaning
    # that would need a name the short call cannot give.
    assert all(len(choices) <= tiny.SIZE + len(tiny.SPLIT) and not {"skill experience", "skill years"} & set(choices)
               for _, choices in seen[0])


def test_the_prompt_has_no_profile_fact(monkeypatch, log):
    seen = script(monkeypatch, lambda items: [0])
    tiny.read([field("What is your current employer?")], "Acme", log)
    assert "Northwind" not in json.dumps(seen) and "Jordan" not in json.dumps(seen)


@pytest.mark.parametrize("label", [
    "Are you legally authorized to work in the US?", "Will you require sponsorship?",
    "Do you hold an active security clearance?", "Are you on OPT?", "Do you have a relative at Acme?",
    "I consent to the recording of interviews", "Do you agree to our arbitration terms?",
    "Are you a government official?", "What is your gender?", "Are you a veteran?",
    "If yes, when did you work there?", "Are you a US citizen?",
])
def test_a_refused_wording_never_reaches_the_ai(monkeypatch, log, label):
    seen = script(monkeypatch, lambda items: [0] * len(items))
    found = tiny.read([field(label, "Yes", "No"), field("What is your current employer?")], "Acme", log)
    assert found == [(meanings.UNKNOWN, "refused"), (meanings.UNKNOWN, "none")]
    assert [question for question, _ in seen[0]] == ["What is your current employer?"]


@pytest.mark.parametrize("label, name", [
    ("Have you ever worked for Initrode?", "prior_employment"),
    ("How many years of experience do you have in enterprise sales?", "years_experience"),
])
def test_a_reading_code_cannot_support_is_dropped(label, name):
    f = field(label)
    assert tiny._reading(f, meanings.normalise(label, "Acme"), name) == meanings.UNKNOWN


def test_a_legal_name_chosen_by_the_ai_is_dropped():
    f = field("Are you old enough?", "Yes", "No")
    assert tiny._reading(f, "are you old enough", "at_least_18") == meanings.UNKNOWN


def test_total_years_is_read(monkeypatch):
    f = field("How many years of professional experience do you have?")
    key = meanings.normalise(f.label, "Acme")
    assert tiny._reading(f, key, "years_experience") == Meaning("years_experience")


def test_a_negated_question_gets_negative_polarity():
    f = field("Are you unable to relocate?", "Yes", "No")
    assert tiny._reading(f, "are you unable to relocate", "willing_to_relocate").polarity == "negative"


@pytest.mark.parametrize("numbers, why", [([-1], "special"), ([0], "none"), ([99], "none"), ([-7], "none"),
                                          ([], "none"), ([1, 1], "none")])
def test_special_none_and_unknown_replies(monkeypatch, log, numbers, why):
    script(monkeypatch, lambda items: numbers)
    [(meaning, found)] = tiny.read([field("Do you have CMS experience?")], "Acme", log)
    assert found == why
    assert meaning == (Meaning("custom") if why == "special" else meanings.UNKNOWN)


def test_an_empty_reply_raises(monkeypatch, log):
    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", lambda *a, **k: ai._Result(tokens=None, reply=""))
    with pytest.raises(ai.AIError):
        tiny.read([field("What is your current employer?")], "Acme", log)


def test_a_later_page_has_its_questions_read_too(monkeypatch, log):
    """One call for a page's unread questions: a second page is not left unread for the sake of one call a run."""
    seen = script(monkeypatch, lambda items: [0])
    tiny.read([field("What is your current employer?")], "Acme", log)
    assert tiny.read([field("What is your current job title?")], "Acme", log) == [(meanings.UNKNOWN, "none")]
    assert len(seen) == 2


def test_the_call_is_made_even_when_another_question_stays_open(monkeypatch, log):
    seen = script(monkeypatch, lambda items: [0])
    fields = [field("Do you need visa sponsorship?", "Yes", "No"), field("What is your current employer?")]
    found = tiny.read(fields, "Acme", log)
    assert [why for _, why in found] == ["refused", "none"] and len(seen) == 1
    assert [q for q, _ in seen[0]] == ["What is your current employer?"]


def test_a_question_that_lists_several_countries_is_refused(monkeypatch, log):
    seen = script(monkeypatch, lambda items: [0])
    found = tiny.read([field("Do you live in Canada, Germany or the United Kingdom?", "Yes", "No")], "Acme", log)
    assert found[0][1] == "refused" and seen == []
