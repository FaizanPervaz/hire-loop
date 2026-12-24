"""Written answers drafted from the CV and the job page, true only (ini-51r.46 point 6, arch D1-D9)."""

import pytest

from hireloop import ai, drafts

LINES = [
    {"n": 1, "text": "Built a WebSocket feed in Python for 40 traders", "kind": "job", "not_done": False},
    {"n": 2, "text": "I want to learn Rust", "kind": "other", "not_done": True},
    {"n": 3, "text": "No experience with Kubernetes", "kind": "skills", "not_done": True},
    {"n": 4, "text": "Python, TypeScript", "kind": "skills", "not_done": False},
]
JOB = {"title": "Backend Engineer", "company": "Acme", "text": "We build real-time speech APIs."}
ASKED = [{"q": 0, "question": "Describe one thing you built.", "limit": 600}]


def good(text="I built a WebSocket feed in Python for 40 traders.", lines=(1,), job=()):
    return {"text": text, "lines": list(lines), "job": list(job)}


SECOND = good("At that job the Python feed served the traders.")


def standin(monkeypatch, sentences, verdicts=None):
    """The writer replies ``sentences``; the checker says yes to all unless told. Returns the prompts."""
    prompts = []

    def ask(**call):
        prompts.append(call["prompt"])
        assert call["purpose"] == "essay"
        if len(prompts) == 1:
            return {"drafts": [{"q": 0, "sentences": sentences}]}
        count = call["prompt"].count('"claim"')
        return {"ok": [True] * count if verdicts is None else verdicts}

    monkeypatch.setattr(drafts.ai, "ask", ask)
    return prompts


class Log:
    def write(self, *args, **fields):
        pass


def test_a_draft_of_sourced_sentences_names_its_lines(monkeypatch):
    prompts = standin(monkeypatch, [good(), SECOND])
    found = drafts.write(LINES, JOB, ASKED, Log())
    assert found[0]["text"].startswith("I built a WebSocket feed") and found[0]["lines"] == [LINES[0]["text"]]
    assert len(prompts) == 2  # one to write, one to check


@pytest.mark.parametrize("bad", [
    good("I led the team.", lines=()), good("I know Rust well.", lines=(2,)), good("I ran Kubernetes.", lines=(3,)),
    good("I served 400 traders.", lines=(1,)), good("I built it with Kafka.", lines=(1,)),
    good("Kafka was my daily tool.", lines=(1,)), good("Your speech APIs moved me.", job=("words not on the page",), lines=()),
    good("I used line nine.", lines=(9,)),
], ids=["no source", "a wish", "a denial", "a number of its own", "a name of its own", "a name first", "job words not there",
        "no such line"])
def test_what_has_no_source_never_stands_in_a_draft(monkeypatch, bad):
    standin(monkeypatch, [good(), SECOND, bad])
    text = drafts.write(LINES, JOB, ASKED, Log())[0]["text"]
    assert bad["text"] not in text and SECOND["text"] in text


def test_what_the_checker_does_not_confirm_goes(monkeypatch):
    standin(monkeypatch, [good(), SECOND, good("I led the team in Python.", lines=(1,))], verdicts=[True, True, False])
    assert "led the team" not in drafts.write(LINES, JOB, ASKED, Log())[0]["text"]


@pytest.mark.parametrize("verdicts", [[], [True], ["yes", "yes"], [False, False]])
def test_a_check_that_says_nothing_clear_leaves_no_draft(monkeypatch, verdicts):
    standin(monkeypatch, [good(), SECOND], verdicts=verdicts)
    assert drafts.write(LINES, JOB, ASKED, Log()) == {}


def test_an_ai_that_fails_leaves_no_draft(monkeypatch):
    def fail(**call):
        raise ai.AIError("timeout")

    monkeypatch.setattr(drafts.ai, "ask", fail)
    assert drafts.write(LINES, JOB, ASKED, Log()) == {}


def test_without_lines_nothing_is_asked_of_the_ai(monkeypatch):
    prompts = standin(monkeypatch, [good()])
    assert drafts.write([], JOB, ASKED, Log()) == {} and prompts == []


@pytest.mark.parametrize("question, help_text, may", [
    ("Describe one thing you built.", "", True), ("Tell us in your own words why.", "", False),
    ("Why us?", "Please answer without AI.", False), ("Did you use AI to write this application?", "", False),
    ("I wrote this myself", "", False), ("How do you use AI in your work?", "", True),
])
def test_which_questions_may_be_drafted(question, help_text, may):
    assert drafts.may_draft(question, help_text) is may
