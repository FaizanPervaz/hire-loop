"""P0, ini-51r.10: a label that is only an option ("Yes") is not a question.

Copy this file into tests/ and the bad_cache folder into tests/data/bad_cache.
The bad cache is the real one from the Lever/Ashby scout: "yes" -> willing_onsite.
"""

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop import agent, ai
from hireloop.app import view
from hireloop.runlog import read_run
from hireloop.browser import open_page

HERE = Path(__file__).parent
BAD_CACHE = next(p for p in (HERE / "data" / "bad_cache", HERE / "bad_cache") if p.exists())


def radios(question, name, options=("Yes", "No")):
    """A radio group whose question is plain text, as on the Lever and Ashby cards: no legend, no group label."""
    boxes = "".join(f'<input type=radio name={name} id={name}{n} required><label for={name}{n}>{o}</label>'
                    for n, o in enumerate(options))
    return f"<div><div>{question}</div>{boxes}</div>"


OFFICE = radios("Can you work 3 days a week in the office?", "office")
LEGAL = radios("Are you legally authorized to work in the US?", "legal")
SPONSOR = radios("Will you now or in the future require visa sponsorship?", "sponsor")


@pytest.fixture(scope="module")
def page():
    with open_page() as page:
        yield page


@pytest.fixture
def asked(monkeypatch):
    seen = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        if isinstance(sent, list):  # the short call of a known site: [wording, choices]
            seen.extend(label for label, _ in sent)
            return {"a": [0] * len(sent)}
        if kwargs.get("purpose") != "understand":  # the work-out call: what it is asked counts as sent too
            seen.extend(q.get("question", "") for q in sent.get("questions", []))
            return {"drafts": []}
        questions = sent["questions"]
        seen.extend(q["label"] for q in questions)
        return {"answers": [{"n": q["n"], "options": {"Yes": "yes", "No": "no"},
                             "meaning": {"meaning": "willing_onsite", "polarity": "positive"}} for q in questions]}

    monkeypatch.setattr(ai, "ask", ask)
    return seen


def apply(page, tmp_path, body, **extra):
    html = f"<form><h2>Questions</h2>{body}<button type=submit>Submit application</button></form>".encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("content-type", "text/html")
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            pass

    profile = extra.pop("profile", "profiles/test.json")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        end = agent.run(page, f"http://127.0.0.1:{server.server_port}/c/jobs/1", cache_dir=tmp_path / "cache",
                        profile_path=profile, runs_dir=tmp_path / "runs", **extra)
    finally:
        server.shutdown()
        server.server_close()
    return end, page.evaluate("() => [...document.querySelectorAll('input:checked')].map(e => e.id)")


@pytest.mark.parametrize("second", [LEGAL, SPONSOR], ids=["authorization", "sponsorship"])
def test_a_reading_of_a_bare_yes_is_never_made_or_carried_over(page, asked, tmp_path, second):
    apply(page, tmp_path, OFFICE)  # its question is read now, so it may be answered
    first = set((tmp_path / "runs").glob("*.jsonl"))
    end, ticked = apply(page, tmp_path, second)
    log = next(f for f in (tmp_path / "runs").glob("*.jsonl") if f not in first)
    read = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    used = [(line["method"], line["detail"].get("meaning")) for line in read if line.get("kind") == "understand"]
    # The office reading never reaches the legal question: it is read by a written rule, from its own words.
    assert used and all(method == "rule" and meaning != "willing_onsite" for method, meaning in used)
    assert ticked in ([], ["legal0"], ["sponsor1"])  # what the test profile says
    assert not [label for label in asked if label.strip().lower() in ("yes", "no", "")]


def readings(tmp_path):
    """(method, meaning) of every question understood in the runs under tmp_path."""
    lines = [json.loads(line) for log in (tmp_path / "runs").glob("*.jsonl")
             for line in log.read_text(encoding="utf-8").splitlines()]
    return [(line["method"], line["detail"].get("meaning")) for line in lines if line.get("kind") == "understand"]


def profile_without_authorization(tmp_path):
    data = json.loads((HERE.parent / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["work_status"]["US"]["authorized"] = False
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("body", [LEGAL, SPONSOR], ids=["authorization", "sponsorship"])
def test_a_bad_entry_already_in_the_cache_is_ignored(page, asked, tmp_path, body):
    shutil.copytree(BAD_CACHE, tmp_path / "cache")
    end, ticked = apply(page, tmp_path, body, no_ai=True)
    # The page's question is read now, so it may be answered; never from the cache, never as the bad entry says.
    assert [(method, meaning) for method, meaning in readings(tmp_path)
            if method == "cache" or meaning == "willing_onsite"] == []
    assert readings(tmp_path) and all(method == "rule" for method, _ in readings(tmp_path))
    assert ticked in ([], ["legal0"], ["sponsor1"])  # what the test profile says: authorized, needs no sponsorship


def test_the_bad_cache_never_ticks_yes_for_a_person_who_is_not_authorized(page, asked, tmp_path):
    shutil.copytree(BAD_CACHE, tmp_path / "cache")
    end, ticked = apply(page, tmp_path, LEGAL, no_ai=True, profile=profile_without_authorization(tmp_path))
    assert "legal0" not in ticked
    assert readings(tmp_path)
    assert all(method == "rule" and meaning == "work_authorized" for method, meaning in readings(tmp_path))


PICTURE = "<img alt='' width=400 height=30 src='data:image/gif;base64,R0lGODlhAQABAAAAACw='>"


@pytest.mark.parametrize("body", [radios("", "blank"), radios(PICTURE, "picture")], ids=["no-text", "picture"])
@pytest.mark.parametrize("cached", [False, True], ids=["empty-cache", "bad-cache"])
def test_a_question_that_cannot_be_named_is_left_to_the_person(page, asked, tmp_path, body, cached):
    if cached:
        shutil.copytree(BAD_CACHE, tmp_path / "cache")
    before = {f.name: f.read_text(encoding="utf-8") for f in (tmp_path / "cache").rglob("*.json")}
    end, ticked = apply(page, tmp_path, body)
    assert ticked == [] and end["outcome"] == "needs_person" and end["reason"]
    assert not asked
    learned = [json.loads(f.read_text(encoding="utf-8"))["questions"] for f in (tmp_path / "cache" / "versions").glob("*.json")
               if f.name not in before]  # the cache's own versions; other files beside them hold no readings
    assert [q for q in view.summary(read_run(next((tmp_path / "runs").glob("*.jsonl")))[0])["open"]
            if q["label"].startswith("A box with no question, number 1 on the form")]
    bad = json.loads((BAD_CACHE / "versions" / "5.json").read_text(encoding="utf-8"))["questions"]
    assert all(set(questions) <= set(bad if cached else {}) for questions in learned)
