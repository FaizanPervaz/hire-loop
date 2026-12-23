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
        questions = json.loads(kwargs["prompt"])["questions"]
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

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        end = agent.run(page, f"http://127.0.0.1:{server.server_port}/c/jobs/1", cache_dir=tmp_path / "cache",
                        profile_path="profiles/test.json", runs_dir=tmp_path / "runs", **extra)
    finally:
        server.shutdown()
        server.server_close()
    return end, page.evaluate("() => [...document.querySelectorAll('input:checked')].map(e => e.id)")


@pytest.mark.parametrize("second", [LEGAL, SPONSOR], ids=["authorization", "sponsorship"])
def test_a_reading_of_a_bare_yes_is_never_made_or_carried_over(page, asked, tmp_path, second):
    for body in (OFFICE, second):
        end, ticked = apply(page, tmp_path, body)
        assert (end["outcome"], ticked) == ("needs_person", [])
    assert not [label for label in asked if label.strip().lower() in ("yes", "no", "")]


@pytest.mark.parametrize("body", [LEGAL, SPONSOR], ids=["authorization", "sponsorship"])
def test_a_bad_entry_already_in_the_cache_is_ignored(page, asked, tmp_path, body):
    shutil.copytree(BAD_CACHE, tmp_path / "cache")
    end, ticked = apply(page, tmp_path, body, no_ai=True)
    assert ticked == [] and end["outcome"] != "ready"
