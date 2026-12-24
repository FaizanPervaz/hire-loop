"""A known site and an AI that does not answer: no further call, a true reason, read on the next visit (ini-51r.46)."""

import json
import shutil

import pytest

from hireloop import agent, ai, cv
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run

SAID = "The AI did not answer, so I did not read this question. Run it again later"
NOT_SET_UP = "The AI is not set up or is signed out, so I did not read this question. Sign in, then run it again"
FIRST = '<label for="first_name">First Name*</label><input id="first_name" required>'
NEW = '<label for="w">Which zorp do you like?*</label><textarea id="w" required></textarea>'


def site(tmp_path, monkeypatch, fails, kind):
    """A known site at a stand-in AI that raises ``kind`` for the purposes in ``fails``."""
    calls = []

    def ask(**call):
        calls.append(call["purpose"])
        if call["purpose"] in fails:
            raise ai.AIError(kind)
        sent = json.loads(call["prompt"])
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        if call["purpose"] != "understand":
            return {"drafts": []}
        return {"answers": [{"n": q["n"], "options": {},
                             "meaning": {"meaning": "why_company" if q["label"].startswith("Why") else "unknown"}}
                            for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    line = {"n": 1, "text": "Built zorp tools", "kind": "job", "not_done": False}
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: calls.append("cv") or [line])
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person)

    def visit(company, more):
        with open_page() as page:
            body = f"<title>Engineer at {company}</title><form>{FIRST}{more}<button>Submit application</button></form>"
            page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache",
                            runs_dir=tmp_path / "runs", profile_path=tmp_path / "profile.json", private=True)
            name = page.input_value("#first_name")
        return end, name, view.summary(read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0])

    visit("acme", "")  # the site is known from here; no AI call is needed
    calls.clear()
    return visit, calls


@pytest.mark.parametrize("kind, said", [("timeout", SAID), ("rate_limited", SAID), ("bad_json", SAID),
                                        ("other", SAID), ("empty", SAID), ("logged_out", NOT_SET_UP)])
def test_no_further_call_and_the_next_visit_reads_it(tmp_path, monkeypatch, kind, said):
    fails = {"understand"}
    visit, calls = site(tmp_path, monkeypatch, fails, kind)
    end, name, card = visit("other", NEW)
    assert name == "Robin" and end["outcome"] == "needs_person", end["reason"]
    assert set(calls) == {"understand"}, calls  # the reading (and its retry); no work-out call, no CV call
    assert [q["why"] for q in card["open"]] == [said]
    fails.clear()
    calls.clear()
    _, _, card = visit("other", NEW)
    assert calls[0] == "understand" and said not in [q["why"] for q in card["open"]], calls


def test_a_text_that_may_not_be_sent_is_no_failure_of_the_ai(tmp_path, monkeypatch):
    visit, _ = site(tmp_path, monkeypatch, {"understand"}, "private")
    _, _, card = visit("other", NEW)
    assert [q["why"] for q in card["open"]] == ["I did not read this question, so please answer it yourself"]


@pytest.mark.parametrize("kind, said", [
    ("timeout", "The AI did not answer, so I could not work this one out. Run it again later"),
    ("logged_out", "The AI is not set up or is signed out, so I could not work this one out. Sign in, then run it again"),
])
def test_a_failed_work_out_does_not_say_the_cv_was_searched(tmp_path, monkeypatch, kind, said):
    visit, calls = site(tmp_path, monkeypatch, {"essay"}, kind)
    _, _, card = visit("other", NEW)
    assert "essay" in calls and [q["why"] for q in card["open"]] == [said], calls


LOST = "The AI did not answer, so I could not work this one out. Run it again later"


def test_a_failed_work_out_switches_the_ai_off_for_the_run(tmp_path, monkeypatch):
    """The next page must not wait for it again."""
    visit, _ = site(tmp_path, monkeypatch, {"essay"}, "timeout")
    seen, write = [], agent.Run.draft_written

    def spy(run, job):
        write(run, job)
        seen.append(run.ai_down)

    monkeypatch.setattr(agent.Run, "draft_written", spy)
    visit("other", NEW)
    assert seen == ["timeout"]


def test_an_essay_question_does_not_say_not_in_your_profile_when_the_ai_was_down(tmp_path, monkeypatch):
    fails = set()
    visit, calls = site(tmp_path, monkeypatch, fails, "timeout")
    monkeypatch.setattr(agent.cvlines, "stored", lambda folder: [])
    why = '<label for="y">Why do you want to work here?*</label><textarea id="y" required></textarea>'
    shutil.rmtree(tmp_path / "cache", ignore_errors=True)
    visit("acme", why)  # an essay question already read, on a site that is known from here
    fails.add("understand")
    calls.clear()
    _, _, card = visit("other", NEW + why)
    assert "essay" not in calls
    assert sorted(q["why"] for q in card["open"]) == sorted([SAID, LOST]), card["open"]


def test_a_broken_cv_is_not_the_ai_not_answering(tmp_path, monkeypatch):
    visit, _ = site(tmp_path, monkeypatch, set(), "timeout")

    def broken(folder, log):
        raise cv.CvError("unreadable")

    monkeypatch.setattr(agent.cvlines, "lines", broken)
    _, _, card = visit("other", NEW)
    assert [q["why"] for q in card["open"]] == [
        "I could not read your CV, so I could not work this one out. Add your CV again, then run it again"]


def test_no_writing_call_after_the_cv_reading_found_the_ai_down(tmp_path, monkeypatch):
    visit, calls = site(tmp_path, monkeypatch, set(), "timeout")

    def down(folder, log):
        raise ai.AIError("timeout")

    monkeypatch.setattr(agent.cvlines, "lines", down)
    _, _, card = visit("other", NEW)
    assert "essay" not in calls and [q["why"] for q in card["open"]] == [LOST], calls
