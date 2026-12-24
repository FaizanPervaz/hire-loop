"""arch: the person's window (--assist). What the person puts in is theirs; what the site puts in is not.

The person works with real keys and clicks, the site by script. Every form has one question that opens the window.
"""

import pytest

from hireloop import agent
from tests.test_agent import apply, calls, page, serve  # noqa: F401
from tests.test_assist import Person
from tests.test_cv_box import paged

NAME = '<label for="n">Full name*</label><input id="n" required>'
ASK = '<label for="q0">Zorp preference*</label><input id="q0" required>'
FAR = '<label for="far">How far is your home from us?</label><input id="far">'


def form(more, script=""):
    return (f"<title>Engineer at Acme</title><form>{NAME}{ASK}{more}<button>Submit application</button></form>"
            f"<script>{script}</script>")


def typed(page, selector, text):
    page.click(selector)
    page.keyboard.press("Control+A")
    page.keyboard.type(text)
    page.keyboard.press("Tab")


def go(page, tmp_path, more, act, script="", window=lambda q: True):
    """Every open question is left to the window; there the person answers q0 and then does ``act``."""
    def during():
        typed(page, "#q0", "Blue zorp")
        act and act()

    serve(page, form(more, script))
    end = apply(page, "acme", tmp_path, person=Person(lambda q: agent.IN_BROWSER, during=during))
    assert page.input_value("#q0") == "Blue zorp", "the answer in the text box was lost"
    return end


SELECT = '<label for="s">Favourite blorp*</label><select id="s" required><option value="">Choose</option><option value="1">Red</option><option value="2">Blue</option></select>'
RADIO = ('<fieldset><legend>Preferred zib*</legend><label><input type="radio" name="r" id="r1" value="1" required>One</label>'
         '<label><input type="radio" name="r" id="r2" value="2">Two</label></fieldset>')
TICK = '<label><input type="checkbox" id="c" required>I accept the arbitration agreement.*</label>'
AREA = '<label for="t">Tell us about your zorps*</label><textarea id="t" required></textarea>'
BOXES = '<fieldset><legend>Which blips do you know?*</legend><label><input type="checkbox" id="b1">Alpha</label><label><input type="checkbox" id="b2">Beta</label></fieldset>'


def pick(page):
    page.focus("#s")
    page.keyboard.type("Blue")
    page.keyboard.press("Tab")


OWN = {"text only": ("", None, "() => true"),
       "select": (SELECT, pick, "() => document.getElementById('s').value === '2'"),
       "radio": (RADIO, lambda p: p.click("#r2"), "() => document.getElementById('r2').checked"),
       "checkbox": (TICK, lambda p: p.click("#c"), "() => document.getElementById('c').checked"),
       "several boxes": (BOXES, lambda p: p.click("#b2"), "() => document.getElementById('b2').checked"),
       "long text": (AREA, lambda p: typed(p, "#t", "Three of them"), "() => document.getElementById('t').value === 'Three of them'")}


@pytest.mark.parametrize("kind", sorted(OWN))
def test_what_the_person_puts_in_stays(page, calls, tmp_path, kind):
    more, act, kept = OWN[kind]
    end = go(page, tmp_path, more, act and (lambda: act(page)))
    assert page.evaluate(kept) and end["outcome"] == "ready", end["reason"]


def test_a_guess_the_person_corrects_is_theirs(page, calls, tmp_path):
    more = FAR.replace("us?", "us?*").replace('id="far"', 'id="far" value="12 km" required')
    end = go(page, tmp_path, more, lambda: typed(page, "#far", "5 km"))
    assert page.input_value("#far") == "5 km" and end["outcome"] == "ready", end["reason"]


def test_an_optional_box_nobody_asked_about_is_theirs_too(page, calls, tmp_path):
    end = go(page, tmp_path, FAR, lambda: typed(page, "#far", "5 km"))
    assert page.input_value("#far") == "5 km" and end["outcome"] == "ready", end["reason"]


def test_an_answer_on_page_one_of_two(page, calls, tmp_path, monkeypatch):
    run = agent.run
    person = Person(lambda q: agent.IN_BROWSER, during=lambda: typed(page, "#q0", "Blue zorp"))
    monkeypatch.setattr(agent, "run", lambda *a, **k: run(*a, **k, person=person))
    end, _ = paged(page, tmp_path, NAME + ASK, '<label for="e">Email*</label><input id="e" required>')
    assert page.input_value("#q0") == "Blue zorp" and end["outcome"] == "ready", end["reason"]


# The other side: what the site puts in while the person has the window is not theirs.
PUT = "document.getElementById('far').value = '12 km'"


def test_a_guess_that_comes_while_the_window_is_open_is_not_theirs(page, calls, tmp_path):
    end = go(page, tmp_path, FAR, lambda: page.evaluate(PUT))
    assert page.input_value("#far") == "" or end["outcome"] != "ready"


def test_a_question_the_person_left_and_the_site_filled_is_not_answered(page, calls, tmp_path):
    more = FAR.replace("us?", "us?*").replace('id="far"', 'id="far" required')
    end = go(page, tmp_path, more, lambda: page.evaluate(PUT))
    assert end["outcome"] != "ready"


def test_a_guess_that_cannot_be_emptied_and_nobody_touched_is_not_ready(page, calls, tmp_path):
    more = FAR.replace("us?", "us?*").replace('id="far"', 'id="far" value="12 km" required')
    end = go(page, tmp_path, more, None, script="setInterval(() => { const e = document.getElementById('far'); if (!e.value) e.value = '12 km' }, 20)")
    assert end["outcome"] != "ready"
