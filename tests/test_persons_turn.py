"""While it is the person's turn the page may load, never send (ini-51r.41, qa1 item 5)."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import agent
from hireloop.browser import open_page
from tests.test_assist import Person

FORM = b"""<!doctype html><meta charset="utf-8"><form>
<label for="q">Zorp preference*</label><input id="q" required>
<button type="submit">Submit application</button></form>
<div id="div" onclick="fetch('/sent', {method: 'POST'})">Submit my application</div>
<button type="button" id="done" onclick="fetch('/sent', {method: 'PUT'})">Done</button>
<button type="button" id="down" onmousedown="navigator.sendBeacon('/sent', 'x')">Go on</button>
<div id="worker" onclick="new Worker(URL.createObjectURL(new Blob(['fetch(&quot;' + location.origin +
  '/sent&quot;, {method: &quot;POST&quot;})'])))">work</div>"""


@pytest.fixture
def site():
    sent, loaded = [], []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body=b"ok"):
            self.send_response(200)
            self.send_header("content-type", "text/html")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            loaded.append(self.path)
            if "email=" in self.path or self.headers.get("Upgrade") or self.path.startswith("/away"):
                sent.append("GET")
            self.reply(FORM if "jobs" in self.path else b"ok")

        def do_POST(self):
            sent.append(self.command)
            self.reply()

        do_PUT = do_POST

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/c/jobs/1", sent, loaded
    server.shutdown()
    server.server_close()


def run(page, url, tmp_path, person):
    return agent.run(page, url, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                     profile_path="profiles/test.json", person=person, no_ai=True)


def test_nothing_the_page_does_can_send_during_the_persons_turn(site, tmp_path):
    url, sent, _ = site
    with open_page() as page:
        def press_everything():
            for ident in ("div", "done", "down", "worker"):
                page.click(f"#{ident}")
            page.wait_for_timeout(800)

        run(page, url, tmp_path, Person(lambda q: "Quux", during=press_everything))
        assert sent == []
        page.evaluate("fetch('/other', {method: 'POST'})")  # the agent's own turn is open again
        page.evaluate("fetch('/sent', {method: 'POST'}).catch(() => {})")  # but not for a refused address
        page.wait_for_timeout(500)
        assert sent == ["POST"]
    log = next((tmp_path / "runs").glob("*.jsonl")).read_text(encoding="utf-8")
    assert "blocked while it was your turn: POST 127.0.0.1" in log


def test_the_page_stays_alive_while_the_terminal_waits(site, tmp_path):
    url, sent, loaded = site
    with open_page() as page:
        class Slow(Person):
            def __init__(self):
                super().__init__(lambda q: None)
                self.ask_line = lambda prompt: time.sleep(1.5) or ""

            def ask(self, questions):
                page.evaluate("setTimeout(() => { fetch('/later'); fetch('/sent', {method: 'POST'}) }, 200)")
                self.ask_line("? ")
                self.seen = list(loaded)
                return [None for _ in questions]

        person = Slow()
        run(page, url, tmp_path, person)
    assert "/later" in person.seen and sent == []


@pytest.mark.parametrize("script", [
    "fetch('/s?email=jordan.sample@example.com')",
    "new Image().src = '/s?email=jordan.sample%40example.com'",
    "location.href = '/away'",
    "new WebSocket(location.origin.replace('http', 'ws') + '/ws')",
    "setInterval(() => fetch('/sent', {method: 'POST'}).catch(() => {}), 200)",
])
def test_neither_a_get_with_the_applicants_data_nor_a_socket_nor_a_retry_gets_out(site, tmp_path, script):
    url, sent, _ = site
    with open_page() as page:
        def act():
            page.evaluate(f"() => {{ {script} }}")
            page.wait_for_timeout(600)

        run(page, url, tmp_path, Person(lambda q: None, during=act))
        page.wait_for_timeout(700)
        assert sent == [] and page.url == url


@pytest.mark.parametrize("method,args", [("ask", ([],)), ("wait_in_browser", ([],)), ("confirm_saved", ([],))])
def test_every_wait_for_the_person_is_inside_their_turn_whoever_calls(site, tmp_path, method, args):
    """qa1: the job-country and saved-answer questions asked outside the block."""
    url, sent, _ = site
    with open_page() as page:
        page.goto(url)

        def send(*ignored):
            page.evaluate("() => { fetch('/sent', {method: 'POST'}).catch(() => {}); "
                          "navigator.sendBeacon('/sent', 'x'); location.href = '/away' }")
            page.wait_for_timeout(600)
            return []

        class Anyone:
            ask = wait_in_browser = confirm_saved = staticmethod(send)

            def may_save(self, field, meaning):
                return False

        log = agent.RunLog(tmp_path)
        profile = agent.profiles.load("profiles/test.json")
        run = agent.Run(page, url, None, profile, "profiles/test.json", log, True, Anyone())
        getattr(run.person, method)(*args)
        page.wait_for_timeout(500)
        log.close()
        assert sent == [] and page.url == url
