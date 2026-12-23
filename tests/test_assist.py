"""Assist: collect what the agent cannot answer, ask the person once, fill, stay safe."""

import json

import pytest

from hireloop import agent
from tests.test_agent import FORM, apply, calls, page, serve  # noqa: F401  (fixtures)

EXTRA = """<label for="q1">Zorp preference*</label><input id="q1" required>
  <label for="q2">Favourite blorp*</label><select id="q2" required><option value="">Choose</option>
  <option value="1">Red</option><option value="2">Blue</option></select>
  <label><input type="checkbox" id="box" required>I accept the arbitration agreement.*</label>"""
BODY = FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', EXTRA)


class Person:
    def __init__(self, replies, during=None):
        self.replies, self.during, self.batches = replies, during, []

    def ask(self, questions):
        self.batches.append(questions)
        if self.during:
            self.during()
        return [self.replies(question) for question in questions]


def answers(question):
    label = question.field.label
    if label.startswith("Zorp"):
        return "Quux-4471"
    if label.startswith("Favourite"):
        return question.field.options[1]
    return "yes"


def test_without_a_person_the_run_lists_every_open_question_and_fills_the_rest(page, calls, tmp_path):
    serve(page, BODY)
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "needs_person"
    assert all(word in end["reason"] for word in ("Zorp", "blorp", "arbitration"))
    assert page.locator("#email").input_value()


def test_the_person_is_asked_once_and_their_choice_is_filled_as_chosen(page, calls, tmp_path):
    serve(page, BODY)
    person = Person(answers)
    end = apply(page, "acme", tmp_path, person=person)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert len(person.batches) == 1 and len(person.batches[0]) == 3
    assert page.locator("#q1").input_value() == "Quux-4471"
    assert page.locator("#q2").input_value() == "2"
    assert page.locator("#box").is_checked()


def test_what_the_person_typed_is_in_no_file(page, calls, tmp_path):
    serve(page, BODY)
    apply(page, "acme", tmp_path, person=Person(answers))
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert written and not any(b"Quux-4471" in p.read_bytes() for p in written)
    assert not list(tmp_path.rglob("final.png"))


@pytest.mark.parametrize("reply", [None, agent.IN_BROWSER, "Green"])
def test_a_question_without_a_usable_reply_stays_open(page, calls, tmp_path, reply):
    serve(page, BODY)
    person = Person(lambda q: reply if q.field.label.startswith("Favourite") else answers(q))
    end = apply(page, "acme", tmp_path, person=person)
    assert end["outcome"] == "needs_person" and "blorp" in end["reason"] and "Zorp" not in end["reason"]
    assert page.locator("#q2").input_value() == "" and len(person.batches) == 1


def test_what_the_person_does_in_the_browser_counts(page, calls, tmp_path):
    serve(page, BODY)
    person = Person(lambda q: agent.IN_BROWSER if q.field.label.startswith("Favourite") else answers(q),
                    during=lambda: page.select_option("#q2", "1"))
    assert apply(page, "acme", tmp_path, person=person)["outcome"] == "ready"


def test_submit_stays_blocked_while_the_person_is_asked(page, calls, tmp_path):
    serve(page, BODY)
    urls = []

    def press_submit():
        page.locator("button").click()
        page.evaluate("document.forms[0].requestSubmit()")
        urls.append(page.url)

    end = apply(page, "acme", tmp_path, person=Person(answers, during=press_submit))
    assert urls and urls[0] == page.url and "submitted" not in page.url
    assert end["success"]["submit_not_pressed"] is False and end["outcome"] != "ready"


def test_a_captcha_that_appears_while_asking_still_stops(page, calls, tmp_path):
    serve(page, BODY)
    frame = "document.body.insertAdjacentHTML('beforeend', '<iframe src=\"https://www.recaptcha.net/recaptcha/enterprise/bframe?k=x\"></iframe>')"
    end = apply(page, "acme", tmp_path, person=Person(answers, during=lambda: page.evaluate(frame)))
    assert end["outcome"] == "needs_person" and end["reason"] == "captcha"
    assert page.locator("#q1").input_value() == ""
