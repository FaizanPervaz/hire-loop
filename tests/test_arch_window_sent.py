"""arch: what the person took out or changed in the window, judged by the bytes that leave (qa1's finding on RC B)."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote_plus

import pytest

from hireloop import agent
from hireloop.browser import open_page
from tests.test_agent import ROOT, calls  # noqa: F401
from tests.test_arch_window import typed
from tests.test_assist import Person

OURS = "555 0132"  # part of the phone number of the test person
SAVES = """<script>for (const e of document.querySelectorAll('input')) e.addEventListener('input',
() => fetch('/save', {method: 'POST', body: new URLSearchParams({[e.name]: e.value})}))</script>"""


@pytest.fixture
def portal():
    """Two pages on this PC that keep every byte sent. ``saves``: the page sends each box when it changes."""
    seen = {"sent": [], "saves": "", "ask_on": 1}

    class Handler(BaseHTTPRequestHandler):
        def page(self, number):
            ask = '<label for="q0">Zorp preference*</label><input id="q0" name="q0" required>' if number == seen["ask_on"] else ""
            phone = f'<label for="ph">Phone</label><input id="ph" name="ph{number}">'
            button = "Next" if number == 1 else "Submit application"
            return (f"<title>Engineer at Acme</title><form method='post' action='/two'><p>Step {number} of 2</p>"
                    f"<label for='n'>Full name*</label><input id='n' name='n{number}' required>{phone}{ask}"
                    f"<button>{button}</button></form>{seen['saves']}")

        def reply(self, body):
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(self.page(1))

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
            seen["sent"].append(self.path + " " + unquote_plus(body))
            self.reply(self.page(2) if self.path == "/two" else "")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/one"
    yield seen
    server.shutdown()
    server.server_close()


def go(portal, tmp_path, new):
    """One run; what was sent after the person had changed the phone number."""
    with open_page() as page:
        after = []

        def during():
            assert OURS in page.input_value("#ph"), "the agent had filled it"
            typed(page, "#ph", new) if new else (page.click("#ph"), page.keyboard.press("Control+A"),
                                                 page.keyboard.press("Delete"), page.keyboard.press("Tab"))
            page.wait_for_timeout(300)
            after.append(len(portal["sent"]))
            typed(page, "#q0", "Blue zorp")

        end = agent.run(page, portal["url"], cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=ROOT / "profiles" / "test.json", person=Person(lambda q: agent.IN_BROWSER, during=during))
    return end, portal["sent"][after[0]:]


@pytest.mark.parametrize("saves", ["", SAVES], ids=["sent by Next", "saved at every change"])
@pytest.mark.parametrize("new", ["", "+1 415 555 0199"], ids=["taken out", "corrected"])
def test_our_old_value_leaves_in_no_request_afterwards(portal, calls, tmp_path, new, saves):
    portal["saves"] = saves
    end, sent = go(portal, tmp_path, new)
    assert not saves or any(x.startswith("/save ph1=") and OURS in x for x in portal["sent"]), "the page never saved by itself: nothing measured"
    first = [x for x in sent if "ph1=" in x]
    assert any(x.startswith("/two") for x in sent), f"Next was pressed: {end['reason']}"
    assert not any(OURS in x for x in first), first
    assert not new or any("555 0199" in x for x in first)


@pytest.mark.parametrize("new", ["", "+1 415 555 0199"], ids=["taken out", "corrected"])
def test_the_same_on_page_two(portal, calls, tmp_path, new):
    """Page 2 is not sent; a page that saves by itself would send it."""
    portal["saves"], portal["ask_on"] = SAVES, 2
    _, sent = go(portal, tmp_path, new)
    assert any(x.startswith("/save ph2=") and OURS in x for x in portal["sent"]), "the page never saved by itself: nothing measured"
    assert not any(OURS in x for x in sent if "ph2=" in x), sent
