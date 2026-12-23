"""The replay gets its fair chance and is judged like the agent; nothing is sent."""

import json

import pytest

from experiments import record_replay as r
from hireloop.browser import open_page
from hireloop.types import Field, Option, Question

FORM = {"title": "Engineer", "company": "Acme", "location": "San Francisco, California, United States", "fields": [
    {"id": "first_name", "label": "First Name", "control": "text", "required": True, "options": [], "help": ""},
    {"id": "question_2", "label": "Have you used Acme?", "control": "combobox", "required": True,
     "options": ["Yes", "No"], "help": "Be honest."}]}


def step(label, value=None, slot=None, control="text", ident="gone"):
    return {"key": label.lower(), "label": label, "control": control, "slot": slot, "value": value,
            "locators": [{"by": "id", "value": ident}, {"by": "label", "value": label}]}


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    server = r.serve(FORM)
    steps = [step("First Name*", slot="first_name", ident="first_name"),
             step("Have you used Acme?*", "No", control="combobox"),  # other id, same wording: found by its label
             step("Not on this form", "x")]
    try:
        with open_page() as page:
            found = r.replay(page, f"http://127.0.0.1:{server.server_port}/", steps, tmp_path_factory.mktemp("runs"))
            yield found, r.held(found["run"], found["job"])
    finally:
        server.shutdown()
        server.server_close()


def test_slots_come_from_the_profile_and_a_changed_id_falls_back_to_the_label(played):
    found, holds = played
    assert [s["ok"] for s in found["steps"]] == [True, True, False]
    assert [value for _, value in holds.values()] == ["Jordan", "No"]


def test_a_missing_field_is_skipped_and_the_form_can_still_be_completed(played):
    assert played[0]["completed"] is True


def test_every_step_is_logged_and_no_ai_was_called(played):
    lines = [json.loads(x) for x in played[0]["run"].log.path.read_text(encoding="utf-8").splitlines()]
    assert sum(x["event"] == "step" and x["kind"] == "fill" for x in lines) == 3
    assert not [x for x in lines if x["event"] == "ai_call"] and lines[0]["agent"] == "experiment"


def test_right_wrong_empty_and_unjudged_are_told_apart():
    page = {("a", 0): ("A", "1"), ("b", 0): ("B", "2"), ("c", 0): ("C", ""), ("d", 0): ("D", "4"),
            ("preferred last name", 0): ("Preferred Last Name", "Jordan")}
    got = r.tally(page, {("a", 0): "1", ("b", 0): "9", ("preferred last name", 0): "Jordan"})
    assert (got["required"], got["right"], got["empty"], got["not_judged"]) == (5, 1, ["C"], [["D", "4"]])
    assert [w[0] for w in got["wrong"]] == ["B", "Preferred Last Name"]


def test_help_lines_are_on_the_copy():
    assert 'aria-describedby="question_2-description"' in r.with_help(FORM["fields"][1])
    assert "Be honest." in r.with_help(FORM["fields"][1])


def test_the_person_at_the_recording_only_declines():
    ask = lambda *labels: r.Declines().ask([Question(Field(key="q", label="Q", control="combobox",  # noqa: E731
                                                          options=tuple(map(Option, labels))), "why", False)])[0]
    assert ask("Woman", "Man", "I don't wish to answer") == Option("I don't wish to answer")
    assert ask("Yes", "No") is None and ask() is None
