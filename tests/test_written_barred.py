"""What bars a written or worked-out answer is what the question IS, never a word that merely stands in it
(ini-51r.46: a real form left "How do you utilize AI in your day-to-day workflows?" empty). Invented person only."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from hireloop import agent, cvlines, drafts, meanings, profile as profiles
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.types import Field

HOW = "How do you utilize AI in your day-to-day workflows?"
BUILT = "Describe one thing you have personally built using an AI-assisted dev tool"
PLACE = "Are you located in San Francisco, New York or London?"
MINE = "I use Claude to review my code and to draft tests, and I read every line before it goes in."


def box(label, help_text="", control="textarea", options=()):
    return Field(key="k", label=label, control=control, section="", help=help_text, required=True,
                 options=tuple(SimpleNamespace(label=o, value=o, dom_id=o) for o in options))


def may(label, help_text="", control="textarea", options=(), meaning=None):
    return agent.Run.may_work_out(None, box(label, help_text, control, options), meaning)


@pytest.mark.parametrize("label", [
    HOW, BUILT, "How has AI changed the way you approach your work?", "What excites you about this role?",
    "Why do you want to join our team and our office?", "What have you previously built with LLMs?",
    "Which of the following projects are you proudest of?", "Tell us how you would raise the rate of releases.",
    "What range of systems have you worked on?", "Describe your ideal position and city.",
])
def test_a_word_that_merely_stands_in_a_question_bars_nothing(label):
    assert may(label)


@pytest.mark.parametrize("label", [
    "Are you legally authorized to work in this country?", "Will you need visa sponsorship?",
    "Have you ever been convicted of a crime?", "Do you have a disability or health condition?",
    "Do you consent to our privacy policy?", "I agree to the AI policy of this company.",
    "Did you use AI for this application?", "Do not use AI for this answer. Why us?",
    "Please answer without the help of AI tools: why us?", "We ask that you don't use generative AI here. Why us?",
    "Please refrain from using ChatGPT. What drew you to us?",
    "Was any part of this application written by an LLM?", "Answer in your own words: why us?",
    "If yes, please describe it.", "What is your salary expectation?", "What compensation range are you looking for?",
])
def test_what_the_question_is_still_bars_it(label):
    assert not may(label)


def test_the_help_and_the_choices_bar_it_too():
    assert not may("Tell us more", help_text="Include your visa status.")
    assert not may("Which describes you?", control="select", options=("Veteran", "Not a veteran"))
    assert may("Which tool do you like?", control="select", options=("AI assistant", "Editor"))


@pytest.mark.parametrize("label", [HOW, "How do you use AI tools in your work today?",
                                   "How has AI changed the way you approach your work?",
                                   "Describe your use of AI tools in your day to day."])
def test_their_own_text_answers_a_question_of_how_they_use_ai(label):
    assert agent.asks_how_ai(label)


@pytest.mark.parametrize("label", [BUILT, "Why do you want to work on AI?", "Did you use AI for this application?",
                                   "What do you think about the future of AI?", "Do you use AI?",
                                   "How do you use our product?"])
def test_their_own_text_answers_nothing_else(label):
    assert not agent.asks_how_ai(label)


@pytest.mark.parametrize("text", ["", "xx", "ok", "a b", "Yes.", "12 34", "Claude"])
def test_a_word_or_two_letters_is_no_text_of_theirs(text):
    assert agent.too_short(text)


def test_two_words_are():
    assert not agent.too_short("I review code.")


def test_a_place_question_with_yes_or_no_is_not_where_they_live():
    reading = meanings.Meaning("current_location")
    for label in (PLACE, "Are you currently based in Berlin?", "Do you live in or near London?"):
        assert meanings.guard(box(label, control="text"), reading) == meanings.UNKNOWN
    for label in ("Where are you located?", "Current location", "Location (City)"):
        assert meanings.guard(box(label, control="text"), reading) == reading


# the three real wordings, in the app's own folder

FORM = ('<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>'
        f'<label for="a">{HOW}*</label><textarea id="a" required></textarea>'
        f'<label for="b">{BUILT}*</label><textarea id="b" required></textarea>'
        f'<label for="c">{PLACE}*</label><input id="c" required><button>Submit application</button></form>')
LINE = "Built a code review helper with Claude in Python"


def folder(tmp_path, how=MINE):
    (tmp_path / "cv.pdf").write_bytes(b"%PDF-1.4 zorp")
    (tmp_path / cvlines.FILE).write_text(json.dumps({
        "schema": 1, "sha256": hashlib.sha256(b"%PDF-1.4 zorp").hexdigest(),
        "lines": [{"n": 1, "text": LINE, "kind": "project", "not_done": False}]}), encoding="utf-8")
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin", "how_i_use_ai": how, "city": "Lahore",
                                                 "country_of_residence": "PK"}
    home.save_profile(tmp_path, person)


def visit(tmp_path, monkeypatch, place="located_in", silent=()):
    calls, worked_on = [], []

    def ask(**call):
        sent = json.loads(call["prompt"])
        if call["purpose"] == "understand":
            calls.append("understand")
            found = []
            for q in sent["questions"]:
                meaning = {"meaning": "unknown"}
                if q["label"].startswith("Are you located"):
                    meaning = {"meaning": place, "polarity": "positive"} | ({"detail": {"places": [
                        {"name": "San Francisco", "country": "US"}, {"name": "New York", "country": "US"},
                        {"name": "London", "country": "GB"}]}} if place == "located_in" else {})
                found.append({"n": q["n"], "meaning": meaning, "options": {}})
            return {"answers": found}
        if '"claim"' in call["prompt"]:
            calls.append("check")
            return {"ok": [True] * call["prompt"].count('"claim"')}
        calls.append("write")
        worked_on.extend(q["question"] for q in sent["questions"])
        return {"drafts": [{"q": q["q"], "sentences": [{"text": "I built a code review helper with Claude in Python.",
                                                        "lines": [1], "job": []}]} for q in sent["questions"]
                           if q["question"].rstrip(" *") not in silent]}
    monkeypatch.setattr(agent.ai, "ask", ask)
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=FORM, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/acme/jobs/1", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path=tmp_path / "profile.json", private=True)
        held = {name: page.locator(f"#{name}").input_value() for name in "abc"}
    return calls, worked_on, held, read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]


def test_the_three_real_questions_are_answered(tmp_path, monkeypatch):
    folder(tmp_path)
    calls, worked_on, held, _ = visit(tmp_path, monkeypatch)
    assert held["a"] == MINE and [q.rstrip(" *") for q in worked_on] == [BUILT]
    assert held["b"].startswith("I built a code review helper") and held["c"] == "No", held
    assert visit(tmp_path, monkeypatch)[0] == []


def test_a_reading_an_older_version_saved_is_read_once_more(tmp_path, monkeypatch):
    """Version F read the place question as where they live and kept it."""
    folder(tmp_path)
    with monkeypatch.context() as old:
        old.setattr(meanings, "not_where_they_live", lambda field: False)
        _, _, held, _ = visit(tmp_path, old, place="current_location")
    assert held["c"].startswith("Lahore")
    for saved in (tmp_path / "cache" / "versions").glob("*.json"):  # as the older release saved it: no version
        data = json.loads(saved.read_text(encoding="utf-8"))
        for entries in data["questions"].values():
            for entry in entries:
                entry["meanings_id"] = None
        saved.write_text(json.dumps(data), encoding="utf-8")
    calls, _, held, _ = visit(tmp_path, monkeypatch)
    assert calls == ["understand"] and held["c"] == "No", (calls, held)
    assert visit(tmp_path, monkeypatch)[0] == []


def test_a_junk_text_of_theirs_is_put_into_no_form_and_named(tmp_path, monkeypatch):
    folder(tmp_path, how="xx")
    _, worked_on, held, lines = visit(tmp_path, monkeypatch, silent=(HOW,))
    assert held["a"] == ""
    start = json.dumps([x for x in lines if x.get("event") == "step"])
    assert "too short" in start


YES_NO = (f'<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>'
          f'<label for="c">{PLACE}*</label><select id="c" required><option value="">Select</option><option>Yes</option>'
          '<option>No</option></select><button>Submit application</button></form>')


def test_their_yes_on_the_card_goes_in_over_an_old_place_reading(tmp_path, monkeypatch):
    """The real form: an older version kept "where do you live", and "Yes" given twice was never used."""
    folder(tmp_path)
    monkeypatch.setattr(meanings, "not_where_they_live", lambda field: False)

    def ask(**call):
        sent = json.loads(call["prompt"])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "current_location"}, "options": {}}
                            for q in sent["questions"]]} if call["purpose"] == "understand" else {"drafts": []}
    monkeypatch.setattr(agent.ai, "ask", ask)

    def once(lent=False):
        with open_page() as page:
            page.route("**/*", lambda r: r.fulfill(body=YES_NO, content_type="text/html"))
            end = agent.run(page, "http://127.0.0.1:9/acme/jobs/1", cache_dir=tmp_path / "cache",
                            runs_dir=tmp_path / "runs", profile_path=tmp_path / "profile.json", private=True, lent=lent)
            return page.locator("#c").input_value(), read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]

    held, lines = once()
    assert held == ""
    key = next(x["target"] for x in lines if x.get("event") == "step" and x.get("kind") == "understand"
               and "located" in x["target"])
    person = home.load_profile(tmp_path)
    person["answer_book"] = {f"{key}|{profiles.LENT}": "Yes"}  # as the card sends it, for this application
    home.save_profile(tmp_path, person)
    assert once(lent=True)[0] == "Yes" and once(lent=True)[0] == "Yes"
