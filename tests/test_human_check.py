"""A check for humans with a text box is the person's alone (ini-51r.44, arch T1 to T5)."""

import json

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.runlog import read_run

CHECKS = ["What is 3 + 4?", "Type the letters you see", "Enter the characters shown in the image", "Security code",
          "Captcha", "Verification code", "Please solve: 7 - 2 =", "Are you a robot? Type NO",
          "Anti-spam question: what colour is the sky?", "Enter the code below: X7KP"]
PERSON = ('<label for="first_name">First Name*</label><input id="first_name" required>'
          '<label for="email">Email*</label><input id="email" type="email" required>')


def boxes(labels, mark=""):
    return "".join(f'<p><label for="q{n}">{x}*</label><input id="q{n}" {mark} required></p>'
                   for n, x in enumerate(labels))


def once(tmp_path, monkeypatch, body, says="human_check"):
    """A run with a stand-in AI that calls every question ``says``: (end, typed, what the AI got, the log)."""
    got = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        got.extend(q["label"] for q in sent["questions"])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": says, "country": None, "when": None,
                                                      "polarity": None, "employer": None}, "options": {}}
                            for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    html = f"<title>Engineer at Acme</title><form>{body}<button>Submit application</button></form>"
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path="profiles/test.json")
        typed = [v for n in range(len(CHECKS)) if page.locator(f"#q{n}").count()
                 and (v := page.input_value(f"#q{n}"))]
    return end, typed, got, read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0]


@pytest.mark.parametrize("before", [PERSON, "<h1>One moment</h1>"], ids=["inside a form", "page of its own"])
def test_a_check_the_ai_recognises_is_left_to_the_person(tmp_path, monkeypatch, before):
    end, typed, _, lines = once(tmp_path, monkeypatch, before + boxes(CHECKS))
    assert typed == [] and end["outcome"] == "needs_person" and agent.CHECK_FOR_YOU in end["reason"], end["reason"]
    card = view.summary(lines)
    assert card["open"] == [] and card["state"] == "open" and agent.CHECK_FOR_YOU in card["notes"]


@pytest.mark.parametrize("mark", ['name="captcha_answer"', 'class="g-captcha"', 'autocomplete="one-time-code"'])
def test_a_marked_box_is_never_shown_to_the_ai_even_one_that_would_misread_it(tmp_path, monkeypatch, mark):
    end, typed, got, _ = once(tmp_path, monkeypatch, PERSON + boxes(["What is 3 + 4?"], mark), "years_experience")
    assert typed == [] and got == [] and end["outcome"] == "needs_person", end["reason"]


def test_a_mark_on_the_picture_of_the_box_counts(tmp_path, monkeypatch):
    picture = '<p><img src="/captcha.png" alt=""><label for="q0">Type the letters*</label><input id="q0" required></p>'
    end, typed, got, _ = once(tmp_path, monkeypatch, PERSON + picture, "years_experience")
    assert typed == [] and got == [], end["reason"]


def test_ordinary_boxes_with_code_or_a_number_in_their_label_are_still_filled(tmp_path, monkeypatch):
    body = PERSON + '<label for="q0">Years of experience*</label><input id="q0" required>'
    end, typed, _, _ = once(tmp_path, monkeypatch, body, "years_experience")
    assert typed and end["outcome"] == "ready", end["reason"]


def test_a_box_that_stays_unreadable_is_the_persons_and_is_not_called_a_check(tmp_path, monkeypatch):
    from hireloop.controls import Controls
    real = Controls.find
    marked = agent.Run.marked_check

    def never(self, field):
        def slow(controls, *args, **kwargs):
            raise TimeoutError("planted")
        monkeypatch.setattr(Controls, "find", slow if field.label.startswith("What is") else real)
        try:
            return marked(self, field)
        finally:
            monkeypatch.setattr(Controls, "find", real)

    monkeypatch.setattr(agent.Run, "marked_check", never)
    end, typed, got, _ = once(tmp_path, monkeypatch, PERSON + boxes(["What is 3 + 4?"]), "years_experience")
    assert typed == [] and got == [] and end["outcome"] == "needs_person"
    assert agent.UNREAD_BOX in end["reason"] and agent.CHECK_FOR_YOU not in end["reason"]
