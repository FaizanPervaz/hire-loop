"""What the person chose or typed in the browser window is theirs: the last sweep never takes it (RC A).

A guess of the site that nobody confirmed is still taken out.
"""

import pytest

from hireloop import agent
from tests.test_agent import FORM, apply, calls, page, serve  # noqa: F401  (fixtures)
from tests.test_assist import Person, answers

ASK = '<label for="q9">Favourite thing*</label><input id="q9" required>'  # the one the window is opened for

BOXES = {
    "text": ('<label for="b">Favourite word*</label><input id="b" required>',
             lambda p: p.fill("#b", "Oslo"), "Oslo"),
    "select": ('<label for="b">Favourite colour*</label><select id="b" required><option value="">Choose</option>'
               '<option value="1">Red</option><option value="2">Blue</option></select>',
               lambda p: p.locator("#b").press("B"), "2"),
    "radio": ('<fieldset><legend>Favourite side*</legend><label><input type="radio" id="b" name="s" value="l" required>'
              'Left</label><label><input type="radio" id="b2" name="s" value="r">Right</label></fieldset>',
              lambda p: p.check("#b"), True),
    "checkbox": ('<label><input type="checkbox" id="b" required>Favourite: I accept the arbitration agreement.*</label>',
                 lambda p: p.check("#b"), True),
    "search": ('<label for="b">Favourite town*</label><input id="b" role="combobox" aria-autocomplete="list" required>',
               lambda p: p.locator("#b").press_sequentially("Oslo"), "Oslo"),
    "file": ('<label for="b">Favourite portfolio*</label><input id="b" type="file" required>',
             lambda p: p.set_input_files("#b", files=[{"name": "work.pdf", "mimeType": "application/pdf",
                                                        "buffer": b"%PDF-1.4"}]), 1),
}


def held(page, kind):
    if kind in ("radio", "checkbox"):
        return page.locator("#b").is_checked()
    if kind == "file":
        return page.locator("#b").evaluate("e => e.files.length")
    return page.locator("#b").input_value()


def window(page, act):
    person = Person(lambda q: agent.IN_BROWSER if q.field.label.startswith("Favourite") else answers(q))
    person.wait_in_browser = lambda questions: act(page)
    return person


def body(extra):
    return FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', extra)


@pytest.mark.parametrize("kind", sorted(BOXES))
def test_what_the_person_does_in_the_window_stays(page, calls, tmp_path, kind):
    box, act, expected = BOXES[kind]
    serve(page, body(box))
    end = apply(page, "acme", tmp_path, person=window(page, act))
    assert held(page, kind) == expected
    assert end["outcome"] == "ready", end["reason"]


def guessing(box, value):
    return body(ASK + box + f"<script>setTimeout(() => document.querySelector('#g').value = '{value}', 50)</script>")


@pytest.mark.parametrize("typed", ["Bergen", "GuessTown"])  # a correction, and the same words typed anew
def test_a_guess_the_person_corrects_in_the_window_is_theirs(page, calls, tmp_path, typed):
    serve(page, guessing('<label for="g">Zorp town</label><input id="g">', "GuessTown"))

    def act(p):
        p.fill("#q9", "tea")
        p.fill("#g", "")
        p.locator("#g").press_sequentially(typed)
    end = apply(page, "acme", tmp_path, person=window(page, act))
    assert page.locator("#g").input_value() == typed and end["outcome"] == "ready", end["reason"]


def test_a_value_the_site_puts_in_during_the_window_stays_and_is_not_ready(page, calls, tmp_path):
    """Was "is still taken out". After a window nothing is emptied (RC B): it is named and not ready."""
    serve(page, guessing('<label for="g">Zorp town</label><input id="g">', "GuessTown"))

    def act(p):
        p.fill("#q9", "tea")
        p.evaluate("document.querySelector('#g').value = 'LateGuess'")  # the site, while the person has the window
    end = apply(page, "acme", tmp_path, person=window(page, act))
    assert page.locator("#g").input_value() == "LateGuess"
    assert end["outcome"] == "needs_person" and "Zorp town" in end["reason"], end["reason"]


def test_clicking_into_a_guessed_box_does_not_confirm_it(page, calls, tmp_path):
    serve(page, guessing('<label for="g">Zorp town</label><input id="g">', "GuessTown"))

    def act(p):
        p.fill("#q9", "tea")
        p.click("#g")
    apply(page, "acme", tmp_path, person=window(page, act))
    assert page.locator("#g").input_value() == ""


LIST = ('<label for="b">Favourite city*</label><input id="b" role="combobox" aria-autocomplete="list" '
        'aria-controls="l" readonly required><ul id="l" role="listbox"><li role="option" id="o" onclick="'
        "document.querySelector('#b').value = 'Oslo'" + '">Oslo</li></ul>')


def test_a_list_the_site_writes_itself_is_neither_emptied_nor_ready(page, calls, tmp_path):
    serve(page, body(LIST))
    end = apply(page, "acme", tmp_path, person=window(page, lambda p: p.click("#o")))
    assert page.locator("#b").input_value() == "Oslo"
    assert end["outcome"] == "needs_person" and "Favourite city" in end["reason"], end["reason"]
