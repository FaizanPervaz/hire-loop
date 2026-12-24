"""Step 2 from end to end on practice pages: the person signs in, the form behind is filled, and what the
account holds stays (ini-51r.44, arch G1-G3, G11, G13, G16-G18). No window is shown; a stand-in types."""

import json
import sys
import textwrap
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop import signin
from hireloop.app import child, home
from tests.test_app import app  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
LOGIN = ('<title>Sign in</title><form method="post" action="/login"><input name="email" type="email">'
         '<input name="password" type="password"><button id="go">Sign in</button></form>')
FORM = ('<title>Job at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>'
        '<label for="d">Zorp note</label><input id="d" value="{draft}"><button>Submit application</button></form>')


@pytest.fixture
def portal():
    """The job page asks to sign in until the cookie is there."""
    seen = {"draft": "My own words from last week", "keep": True, "posts": []}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body, headers=()):
            data = body.encode()
            self.send_response(200)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            signed = "in=1" in (self.headers.get("Cookie") or "")
            self.answer(FORM.format(draft=seen["draft"]) if signed else LOGIN)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen["posts"].append(self.path)
            cookie = [("Set-Cookie", "in=1; Path=/")] if seen["keep"] else []
            self.answer("<p>Welcome. <a href='/j'>Back</a></p><script>location.href = '/j'</script>"
                        if seen["keep"] else LOGIN, cookie)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/j"
    yield seen
    server.shutdown()
    server.server_close()


# The run as the app starts it, with a stand-in for the person's hands in a window that is not shown.
STAND_IN = """
import sys
from hireloop import agent, cli

def types(page):
    page.locator("[name=email]").fill("robin@example.com")
    page.locator("[name=password]").fill("invented-password")
    page.locator("#go").click()

real = agent.run
agent.run = lambda *a, **k: real(*a, **{**k, "at_window": types})
sys.exit(cli.main(sys.argv[1:]))
"""


def through_the_app(app, monkeypatch, tmp_path, url):
    wrapper = tmp_path / "stand_in.py"
    wrapper.write_text(textwrap.dedent(STAND_IN), encoding="utf-8")
    real = child.start

    def start(command, out):
        return real([command[0], str(wrapper), *command[3:]], out)  # in place of "-m hireloop"

    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    monkeypatch.setattr(child, "start", start)
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(app.folder, person)
    job = app.add_jobs([url])["jobs"][0]
    return app.jobs.get(job["id"])


def until(condition, seconds=90):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        time.sleep(0.5)
    return condition()


def files_holding(folder, word):
    return [str(p) for p in folder.rglob("*") if p.is_file() and word.encode() in p.read_bytes()]


def test_one_job_through_the_app_signs_in_and_leaves_the_draft(app, monkeypatch, tmp_path, portal):
    job = through_the_app(app, monkeypatch, tmp_path, portal["url"])
    assert until(lambda: job["state"] == "needs_you"), job
    assert app.show(job)["needs"] == {"need": "signin", "why": signin.ASK}
    app.tell(job["id"], {"do": "show"})
    assert until(lambda: job["state"] not in ("needs_you", "working")), job
    card = app.show(job)
    assert portal["posts"] == ["/login"]
    assert job["state"] == "open" and any("already holds" in q["why"] for q in card["open"]), card
    assert files_holding(app.folder, "invented-password") == []  # in no log, picture, database or output
    assert signin.said_yes(app.folder, "127.0.0.1")


def test_a_sign_in_the_site_does_not_keep_ends_the_job(app, monkeypatch, tmp_path, portal):
    portal["keep"] = False
    job = through_the_app(app, monkeypatch, tmp_path, portal["url"])
    assert until(lambda: job["state"] == "needs_you")
    app.tell(job["id"], {"do": "show"})
    time.sleep(5)
    app.tell(job["id"], {"do": "go_on"})  # the person says done; the site asks again
    assert until(lambda: job["state"] not in ("needs_you", "working")), job
    assert "did not keep your sign-in" in app.show(job)["now"] and len(portal["posts"]) == 1


@pytest.mark.parametrize("url, fictional, private, expected", [
    ("http://127.0.0.1:8/j", True, False, True), ("https://jobs.example.test/j", False, True, True),
    ("https://jobs.example.test/j", True, True, False), ("https://jobs.example.test/j", False, False, False),
    ("https://www.linkedin.com/jobs/view/1", False, True, False), ("https://de.indeed.com/x", False, True, False),
    ("", False, True, False),
])
def test_who_may_get_a_sign_in_window(tmp_path, url, fictional, private, expected):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"fictional": fictional}), encoding="utf-8")
    assert signin.may_sign_in(url, path, private) is expected
    assert signin.may_sign_in(url, tmp_path / "missing.json", private) is False


def test_the_portals_hosts_are_wide():
    hosts = signin.portal_hosts(["https://jobs.acme.test/j", None, "https://boards.greenhouse.io/x"], ("lever.co",))
    assert {"jobs.acme.test", "acme.test", "boards.greenhouse.io", "greenhouse.io", "lever.co"} <= hosts
    assert signin.portal_hosts(["http://127.0.0.1:5/j"]) == {"127.0.0.1"}
