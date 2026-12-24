"""arch, on RC C: a box emptied by a button of the page, a second window, and the card of a run without a window."""

import json

from hireloop.app import view
from tests.test_agent import apply, calls, page, serve  # noqa: F401
from tests.test_arch_window import NAME, form, go, typed
from tests.test_arch_window_two import PHONE
from tests.test_assist import Person
from hireloop import agent


def test_an_optional_box_the_person_empties_with_a_button_stays_empty(page, calls, tmp_path):
    clear = PHONE + '<button type="button" id="x" onclick="document.getElementById(\'ph\').value = \'\'">x</button>'
    end = go(page, tmp_path, clear, lambda: page.click("#x"))
    assert page.input_value("#ph") == "" and end["outcome"] == "ready", end["reason"]


def test_a_second_window_keeps_what_was_done_in_the_first(page, calls, tmp_path):
    """The first window takes our number out; a new question opens a second one. The number stays out."""
    more = PHONE + '<div id="m"></div>'
    script = ("document.getElementById('q0').addEventListener('change', () => { const m = document.getElementById('m');"
              "if (!m.firstChild) m.innerHTML = '<label for=\"w\">Second zorp?*</label><input id=\"w\" required>'; })")
    rounds = []

    def during():
        rounds.append(1)
        if len(rounds) == 1:
            page.click("#ph")
            page.keyboard.press("Control+A")
            page.keyboard.press("Delete")
            typed(page, "#q0", "Blue zorp")
        else:
            typed(page, "#w", "Green")

    serve(page, form(more, script))
    end = apply(page, "acme", tmp_path, person=Person(lambda q: agent.IN_BROWSER, during=during))
    assert len(rounds) == 2 and page.input_value("#ph") == "" and page.input_value("#w") == "Green"
    assert page.input_value("#q0") == "Blue zorp" and end["outcome"] == "ready", end["reason"]


def test_the_card_of_a_run_without_a_window_is_as_before():
    """Two boxes with the same words, one filled twice: nothing is dropped, nothing shifts."""
    def fill(target, value, occurrence=0):
        return {"event": "step", "kind": "fill", "ok": True, "target": target, "method": "set_value",
                "detail": {"label": target, "actual": value, "occurrence": occurrence}}

    lines = [{"event": "run_start", "job": {"url": "u"}, "agent": "learn"}, fill("a", "1"), fill("b", "2"), fill("b", "3", 1),
             fill("a", "4"), {"event": "run_end", "outcome": "ready"}]
    said = [(x["label"], x["value"]) for x in view.summary(json.loads(json.dumps(lines)))["filled"]]
    assert said == [("a", "1"), ("b", "2"), ("b", "3"), ("a", "4")]
