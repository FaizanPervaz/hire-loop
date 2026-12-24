"""A portal that wants a human: the run waits, shows the page, goes on once (ini-51r.44, A2 A3)."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import agent, pause
from hireloop.browser import open_page
from hireloop.channel import Channel
from hireloop.runlog import read_run

FORM = """<title>Job at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>
<button type="submit">Submit application</button></form>"""
CHECK = """<title>One moment</title><p>Are you a person?</p>
<button type="button" id="yes" onclick="document.cookie = 'person=1'; location.reload()">Yes, I am</button>"""


@pytest.fixture
def site():
    """A check page until the cookie is there; with ``always`` the check never goes away for a new browser."""
    seen = {"always": False, "passed": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            has = "person=1" in (self.headers.get("Cookie") or "")
            if has and seen["always"] and seen["passed"]:
                has = False  # it comes back in the hidden browser
            seen["passed"] += has
            body = (FORM if has else CHECK).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/j"
    yield seen
    server.shutdown()
    server.server_close()


def says(*messages, runs=None):
    """Each message is sent once the run has said (again) that it waits, as the card does."""
    def asked():
        logs = "".join(p.read_text(encoding="utf-8") for p in runs.glob("*.jsonl")) if runs.exists() else ""
        return logs.count('"waiting": true')

    def lines():
        for number, message in enumerate(messages, 1):
            while asked() < number:
                time.sleep(0.2)
            yield json.dumps(message) + "\n"
        time.sleep(60)

    return Channel(lines())


def run(site, tmp_path, channel, at_window=None):
    with open_page() as page:
        end = agent.run(page, site["url"], cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path="profiles/test.json", no_ai=True, channel=channel, at_window=at_window)
    lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
    return end, [x for x in lines if x["event"] == "human_help" and "waiting" in x], lines


def passes(page):
    page.locator("#yes").click()


def test_the_person_passes_the_check_and_the_same_run_fills_the_form(site, tmp_path):
    end, waits, lines = run(site, tmp_path, says({"do": "show"}, runs=tmp_path / "runs"), passes)
    assert end["outcome"] == "ready", end["reason"]
    assert [x["waiting"] for x in waits] == [True, False]
    assert sum(x["event"] == "run_start" for x in lines) == 1


def test_a_check_that_comes_back_ends_the_run_after_one_round(site, tmp_path):
    site["always"] = True
    end, waits, _ = run(site, tmp_path, says({"do": "show"}, runs=tmp_path / "runs"), passes)
    assert (end["outcome"], end["reason"]) == ("needs_person", "this portal wants a human all the way")
    assert len(waits) == 2  # asked once


def test_nobody_comes_and_nobody_could_answer(site, tmp_path, monkeypatch):
    monkeypatch.setattr(pause, "WAIT_S", 2)
    end, waits, _ = run(site, tmp_path, says(runs=tmp_path / "runs"))
    assert (end["outcome"], end["reason"]) == ("needs_person", "captcha") and len(waits) == 2
    end, waits, _ = run(site, tmp_path, None)
    assert (end["outcome"], end["reason"]) == ("needs_person", "captcha") and waits == []


@pytest.mark.parametrize("body, kind", [
    (CHECK, "check"), ('<input type="password">', "account"), (FORM, None),
    ("<p>Are you a person who likes robots? Apply now.</p><input type='text'>", None), ("<p>Thank you.</p>", None),
])
def test_what_counts_as_a_wall(body, kind):
    with open_page() as page:
        page.set_content(body)
        assert pause.wall(page) == kind
