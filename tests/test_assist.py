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
        if self.during and not any(self.replies(q) == agent.IN_BROWSER for q in questions):
            self.during()
        return [self.replies(question) for question in questions]

    def wait_in_browser(self, questions):
        self.during and self.during()

    def saved(self, field, company):
        return None

    def may_save(self, field, meaning):
        return field.label.startswith("Favourite")

    def save(self, field, company, text):
        self.saved_answers = getattr(self, "saved_answers", []) + [(field.label, company, text)]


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


def test_only_what_may_be_saved_is_saved_after_it_was_filled(page, calls, tmp_path):
    serve(page, BODY)
    person = Person(answers)
    apply(page, "acme", tmp_path, person=person)
    assert person.saved_answers == [("Favourite blorp*", "acme", "Blue")]


def test_a_work_status_question_shows_the_profile_facts_and_not_the_ai_reading(page, monkeypatch, tmp_path):
    reading = {"meaning": "needs_sponsorship", "country": "JOB", "when": "now_or_future", "polarity": "positive"}

    def ask(**kwargs):
        return {"answers": [{"n": q["n"], "options": {}, "meaning": reading}
                            for q in json.loads(kwargs["prompt"])["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.meanings, "guard", lambda field, proposed: proposed)
    serve(page, FORM.replace('<input id="question_2">', '<input id="question_2" required>'))
    person = Person(lambda q: "Quux-4471")
    end = apply(page, "acme", tmp_path, person=person)
    question = person.batches[0][0]
    assert end["outcome"] == "ready" and "US: authorized: yes" in question.facts
    assert "sponsorship" not in question.why


def test_every_answer_and_fill_step_says_required_and_occurrence(page, calls, tmp_path):
    serve(page, BODY)
    apply(page, "acme", tmp_path, person=Person(lambda q: None if q.field.label.startswith("Zorp") else answers(q)))
    log = next((tmp_path / "runs").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()
    steps = [line for line in map(json.loads, log) if line.get("kind") in ("answer", "fill")]
    assert len(steps) > 8 and all({"required", "occurrence"} <= line["detail"].keys() for line in steps)


def test_a_saved_answer_is_used_without_asking(page, calls, tmp_path):
    class Remembers(Person):
        def saved(self, field, company):
            return "Blue" if field.label.startswith("Favourite") else None

    serve(page, BODY)
    person = Remembers(answers)
    assert apply(page, "acme", tmp_path, person=person)["outcome"] == "ready"
    assert [q.field.label for q in person.batches[0]] == ["Zorp preference*", "I accept the arbitration agreement.*"]
    assert page.locator("#q2").input_value() == "2"


@pytest.mark.parametrize("location, country", [
    ("New York City; San Francisco, CA; Austin; Seattle", "US"),
    ("New York City; Gurugram Zorp; Seattle", None),
    ("Atlanta, GA or Remote - United States", "US"),
    ("London", None), ("Toronto, ON, CA", None), ("United States; Canada", None), ("", None), ("Remote", None),
    ("Dublin, CA", None), ("London, United Kingdom", None),
])
def test_a_job_country_needs_every_place_recognised(location, country):
    assert agent.country_of(location) == country


FOLLOW_UP = "If you answered MongoDB Employee, MongoDB Event, or Other, please specify here:"


@pytest.mark.parametrize("label, earlier, applies", [
    (FOLLOW_UP, "LinkedIn", False), (FOLLOW_UP, "Other", True), (FOLLOW_UP, "MongoDB Event", True),
    (FOLLOW_UP, None, False), ('If you answered "Yes" to the above question, please explain', "Yes", True),
    ('If you answered "Yes" to the above question, please explain', "No", False),
    ("If you selected a response other than \u201cnone of the above,\u201d please confirm", "none of the above", False),
    ("If you selected 'Other' for where you learned about us, please share details.", "Other", True),
    ("Anything else? If you like, tell us.", "Other", None),
])
def test_a_follow_up_box_needs_an_answer_it_names(label, earlier, applies):
    assert agent.follow_up_applies(label, earlier, "MongoDB") is applies


SPECIFY = """<label for="f1">Zorp preference*</label><input id="f1" required>
  <label for="f2">If you answered Quux or Other, please specify REQ</label><input id="f2" ATTR>"""


@pytest.mark.parametrize("first, ready, asked", [("Quux", True, 2), ("Blue", True, 1)])
def test_an_optional_or_unmet_follow_up_box(page, calls, tmp_path, first, ready, asked):
    body = SPECIFY.replace("REQ", "").replace("ATTR", "")
    serve(page, FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', body))
    person = Person(lambda q: first)
    end = apply(page, "acme", tmp_path, person=person)
    assert (end["outcome"] == "ready") is ready
    assert page.locator("#f2").input_value() == ""


def test_a_required_follow_up_box_that_is_not_named_is_asked(page, calls, tmp_path):
    body = SPECIFY.replace("REQ", "*").replace("ATTR", "required")
    serve(page, FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', body))
    person = Person(lambda q: "Blue" if q.field.label.startswith("Zorp") else "typed by me")
    assert apply(page, "acme", tmp_path, person=person)["outcome"] == "ready"
    assert [q.field.label[:6] for batch in person.batches for q in batch] == ["Zorp p", "If you"]
    assert page.locator("#f2").input_value() == "typed by me"


@pytest.mark.parametrize("picked, filled", [("US", "0"), ("other / not sure", "")])
def test_an_unknown_job_country_is_asked_once(page, calls, tmp_path, monkeypatch, picked, filled):
    monkeypatch.setattr(agent, "country_of", lambda location: None)
    question = """<label for="s1">Will you now or in the future require visa sponsorship?*</label>
      <select id="s1" required><option value="">Choose</option><option value="1">Yes</option>
      <option value="0">No</option></select>"""
    serve(page, FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', question))
    person = Person(lambda q: next((o for o in q.field.options if o.label == picked), None)
                    if q.field.key == "job country" else None)
    end = apply(page, "acme", tmp_path, person=person)
    assert [q.field.key for batch in person.batches for q in batch].count("job country") == 1
    assert page.locator("#s1").input_value() == filled
    assert (end["outcome"] == "ready") is (filled == "0")


class Returning(Person):
    """Has one saved answer."""

    def __init__(self, change):
        super().__init__(answers)
        self.change, self.shown = change, []

    def saved(self, field, company):
        return "Red" if field.label.startswith("Favourite") else None

    def confirm_saved(self, reused):
        self.shown.append(reused)
        return self.change


@pytest.mark.parametrize("change, value, asked", [(set(), "1", 2), ({0}, "2", 3)])
def test_a_saved_answer_is_shown_and_kept_or_asked_again(page, calls, tmp_path, change, value, asked):
    serve(page, BODY)
    person = Returning(change)
    assert apply(page, "acme", tmp_path, person=person)["outcome"] == "ready"
    assert page.locator("#q2").input_value() == value
    assert [[answer for _, answer in shown] for shown in person.shown] == [["Red"]]
    assert sum(len(batch) for batch in person.batches) == asked


@pytest.mark.parametrize("stop", ["ctrl_c", "window"])
def test_stopping_at_a_question_ends_the_run_cleanly(page, calls, tmp_path, stop):
    serve(page, BODY)

    def reply(question):
        if stop == "ctrl_c":
            raise KeyboardInterrupt
        page.close()
        return None

    end = apply(page, "acme", tmp_path, person=Person(reply))
    assert end["outcome"] == "needs_person"
    assert end["reason"] == (agent.STOPPED if stop == "ctrl_c" else agent.CLOSED)
