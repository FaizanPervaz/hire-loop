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


# The window alone: arch's pages (ini-51r.44, F1 to F7).
CHECK_SCRIPT = """<p>Are you a person?</p><button type="button" id="yes"
onclick="document.cookie='person=1; path=/';location.reload()">Yes</button>"""
CHECK_POST = """<p>Are you a person?</p><form method="post" action="/posted"><button id="yes">Yes, I am</button></form>"""
LATE = """<p>One moment</p><script>setTimeout(() => {
document.body.innerHTML = "<p>Are you a person?</p><button type=button id=yes>Yes</button>"}, 4000)</script>"""
LIMITED = """<p>Access is temporarily restricted. We detected unusual activity.</p>"""


@pytest.fixture
def pages():
    """Paths answer with their page until the cookie is there; every POST is counted and passes the check."""
    posts, served = [], {}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body, cookie=False):
            data = body.encode()
            self.send_response(200)
            if cookie:
                self.send_header("Set-Cookie", "person=1; Path=/")
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            before, after = served.get(self.path, ("", FORM))
            self.answer(after if "person=1" in (self.headers.get("Cookie") or "") else before)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            posts.append(self.path)
            self.answer(FORM, cookie=True)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    yield base, served, posts
    server.shutdown()
    server.server_close()


class Clicks:
    """The person asked to see the window and says nothing more."""

    def drop_waiting(self):
        pass

    def expect(self, kind, seconds):
        if isinstance(kind, tuple):
            return {"do": "show"}
        time.sleep(min(seconds, 0.2))
        return None


class Quiet:
    def write(self, *args, **kwargs):
        pass


def window(url, act=None):
    with open_page() as page:
        return pause.help_window(page.context.browser, url, Clicks(), Quiet(), "captcha", act or (lambda shown: None))


def cookies(state):
    return [cookie["name"] for cookie in state["cookies"]]


def test_a_check_drawn_late_is_not_taken_as_passed(pages, monkeypatch):
    base, served, _ = pages
    served["/late"] = (LATE, LATE)
    monkeypatch.setattr(pause, "WAIT_S", 8)
    assert window(base + "/late") is None


def test_a_page_with_no_check_is_not_taken_as_passed(pages, monkeypatch):
    base, served, _ = pages
    served["/job"] = ("<h1>Engineer</h1>", "<h1>Engineer</h1>")
    monkeypatch.setattr(pause, "WAIT_S", 5)
    assert window(base + "/job") is None


@pytest.mark.parametrize("body", [CHECK_SCRIPT, CHECK_POST], ids=["script", "post"])
def test_a_check_the_person_answers_is_passed(pages, body):
    base, served, posts = pages
    served["/c"] = (body, FORM)
    assert cookies(window(base + "/c", passes)) == ["person"]
    assert len(posts) == (body is CHECK_POST)


@pytest.mark.parametrize("body, act", [
    ('<p>Are you a person?</p><input type="text"><form method="post" action="/posted"><button id="yes">Yes</button></form>',
     passes),
    ('<p>Are you a person?</p><form method="post" action="/posted"><button id="yes">Submit application</button></form>',
     passes),
    ('<p>Welcome.</p><form method="post" action="/posted"></form>',
     lambda shown: shown.evaluate("document.forms[0].submit()")),
    ('<p>Welcome.</p><form method="post" action="/posted"><button id="yes">Yes, I am</button></form>', passes),
], ids=["text box", "submit application", "script on another page", "no check"])
def test_the_help_window_sends_nothing_else(pages, monkeypatch, body, act):
    base, served, posts = pages
    served["/c"] = (body, body)
    monkeypatch.setattr(pause, "WAIT_S", 3)
    window(base + "/c", act)
    assert posts == []


def test_a_restriction_after_the_click_ends_it(pages):
    base, served, _ = pages
    served["/lim"] = (CHECK_SCRIPT, LIMITED)
    with pytest.raises(pause.Restricted):
        window(base + "/lim", passes)


def test_closing_the_window_gives_up(pages):
    base, served, _ = pages
    served["/c"] = (CHECK_SCRIPT, FORM)
    assert window(base + "/c", lambda shown: shown.close()) is None


def test_a_sign_in_page_opens_no_window(pages, tmp_path):
    base, served, _ = pages
    served["/login"] = ('<form><input name="u"><input type="password" name="p"><button>Sign in</button></form>',) * 2
    end, waits, lines = run({"url": base + "/login"}, tmp_path, says(runs=tmp_path / "runs"))
    assert end["outcome"] == "needs_person" and end["reason"].endswith("account wall") and waits == []
    assert sum(x["event"] == "run_start" for x in lines) == 1


def test_the_record_states_the_page_behind_the_check(pages, tmp_path):
    base, served, _ = pages
    job = '<script type="application/ld+json">{"@type":"JobPosting","title":"Job at Acme","hiringOrganization":{"name":"Acme"}}</script>'
    served["/j"] = (CHECK_SCRIPT, FORM + job)
    end, _, lines = run({"url": base + "/j"}, tmp_path, says({"do": "show"}, runs=tmp_path / "runs"), passes)
    start = [x for x in lines if x["event"] == "run_start"]
    assert end["outcome"] == "ready" and len(start) == 1 and start[0]["answer_key"] == "127.0.0.1|acme"


def test_a_check_is_needs_person_for_the_baseline_too():
    wall = agent.Wall("captcha", "http://127.0.0.1/j")
    assert isinstance(wall, agent.Stop) and (wall.outcome, wall.reason) == ("needs_person", "captcha")


def test_apply_is_never_let_through_in_the_help_window(pages, monkeypatch):
    base, served, _ = pages
    apply = '<p>Are you a person?</p><div role="button" id="yes" onclick="document.title = \'sent\'">Apply now</div>'
    served["/c"] = (apply, apply)
    monkeypatch.setattr(pause, "WAIT_S", 3)
    titles = []
    window(base + "/c", lambda shown: (passes(shown), titles.append(shown.title())))
    assert titles == [""]


def test_the_hidden_browser_lets_no_check_post(pages):
    base, served, posts = pages
    served["/c"] = (CHECK_POST, FORM)
    with open_page() as page:
        page.goto(base + "/c")
        passes(page)
        page.wait_for_timeout(500)
    assert posts == []


def test_only_the_cookies_of_the_wall_and_the_job_leave_the_window(pages):
    """arch G13: what the window met elsewhere is not carried into the hidden browser."""
    base, served, _ = pages
    served["/c"] = (CHECK_SCRIPT, FORM)

    def act(shown):
        shown.context.add_cookies([{"name": "elsewhere", "value": "1", "url": "https://other.example/"}])
        passes(shown)

    assert cookies(window(base + "/c", act)) == ["person"]


@pytest.mark.parametrize("frames, allowed, expected", [
    (["https://careers.acme.test/j", "https://boards.greenhouse.io/embed/job_app"], set(),
     "https://boards.greenhouse.io/embed/job_app"),
    (["https://careers.acme.test/j", "https://forms.other.test/f"], {"forms.other.test"}, "https://forms.other.test/f"),
    (["https://careers.acme.test/j", "https://www.google.com/recaptcha/api2/bframe", "about:blank"], set(), None),
    ([], set(), None),
])
def test_only_a_frame_of_a_known_or_allowed_system_lends_its_cookies(frames, allowed, expected):
    from types import SimpleNamespace

    assert agent.frame_of_a_system([SimpleNamespace(url=url) for url in frames], allowed) == expected


def test_only_the_storage_of_the_listed_origins_leaves_the_window(pages):
    """arch G13, storage: what a page of another origin keeps in the window is not carried over."""
    base, served, _ = pages
    served["/c"] = (CHECK_SCRIPT, FORM)
    served["/other"] = ("<p>elsewhere</p>", "<p>elsewhere</p>")

    def act(shown):
        other = shown.context.new_page()
        other.goto(base.replace("127.0.0.1", "localhost") + "/other")
        other.evaluate("localStorage.setItem('theirs', '1')")
        shown.evaluate("localStorage.setItem('mine', '1')")
        passes(shown)

    assert [origin["origin"] for origin in window(base + "/c", act)["origins"]] == [base]
