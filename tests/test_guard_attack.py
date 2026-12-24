"""Every way out of a test that arch could find, each tried against a trap (ini-51r).

The trap is a server on 127.0.0.2. That address never leaves this PC, but it is neither 127.0.0.1 nor
localhost, so the guard has to refuse it like any outside host. A name that does not exist would prove
nothing: it fails without a guard as well. Here a missing guard is SEEN: the trap is hit.
"""

import http.client
import os
import socket
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop import netguard
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
OUTSIDE = "127.0.0.2"
pytestmark = pytest.mark.tries(OUTSIDE)  # on purpose; the guard still has to refuse it


def serve(host, body=b"<p>here</p>"):
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(f"{self.command} {self.path}")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.do_GET()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((host, 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, hits


@pytest.fixture
def trap():
    server, hits = serve(OUTSIDE)
    yield f"http://{OUTSIDE}:{server.server_port}", hits
    server.shutdown()
    server.server_close()


@pytest.fixture
def home():
    """The twin: this PC, which has to stay reachable."""
    server, hits = serve("127.0.0.1")
    yield f"http://127.0.0.1:{server.server_port}", hits
    server.shutdown()
    server.server_close()


BY_PAGE = {
    "open": "location.href = '{t}/open'",
    "fetch": "fetch('{t}/fetch', {{mode: 'no-cors'}})",
    "post": "fetch('{t}/post', {{method: 'POST', mode: 'no-cors', body: 'x'}})",
    "beacon": "navigator.sendBeacon('{t}/beacon', 'x')",
    "picture": "new Image().src = '{t}/picture'",
    "script": "document.head.append(Object.assign(document.createElement('script'), {{src: '{t}/script'}}))",
    "style": "document.head.append(Object.assign(document.createElement('link'), {{rel: 'stylesheet', href: '{t}/style'}}))",
    "font": "new FontFace('x', 'url({t}/font)').load().catch(() => 0)",
    "frame": "document.body.append(Object.assign(document.createElement('iframe'), {{src: '{t}/frame'}}))",
    "link": "(() => {{ const a = document.createElement('a'); a.href = '{t}/link'; a.target = '_blank';"
            " document.body.append(a); a.click(); }})()",
    "socket": "new WebSocket('{t}/socket'.replace('http', 'ws'))",
    "worker": "new Worker(URL.createObjectURL(new Blob([\"fetch('{t}/worker', {{mode: 'no-cors'}})\"])))",
}


@pytest.mark.parametrize("way", sorted(BY_PAGE))
def test_the_browser_reaches_nothing_outside(trap, home, way):
    with open_page() as page:
        page.goto(home[0])
        try:
            page.evaluate(BY_PAGE[way].format(t=trap[0]))
        except Exception:  # refused at once is as good
            pass
        for _ in range(30):  # a dead proxy takes seconds to be refused on Windows
            page.wait_for_timeout(200)
            if trap[1] or OUTSIDE in netguard.tried:
                break
    assert trap[1] == [], "the trap was reached"
    assert OUTSIDE in netguard.tried, "refused, but nobody would see that it was tried"


def ask(how, page, address):
    if how == "page.request":
        page.request.get(address)
    elif how == "context.request":
        page.context.request.get(address)
    elif how == "route.fetch":
        def answer(route):
            try:
                route.fulfill(response=route.fetch(url=address))
            except ConnectionError:  # the guard, inside the handler: Playwright would raise it anywhere later
                route.abort()

        page.route("**/made-up", answer)
        page.goto("http://made-up.test/made-up")
    elif how == "route.continue_":
        page.route("**/made-up", lambda route: route.continue_(url=address))
        page.goto("http://made-up.test/made-up")


@pytest.mark.parametrize("how", ["page.request", "context.request", "route.fetch", "route.continue_"])
def test_playwrights_own_requests_reach_nothing_outside(trap, how):
    with open_page() as page:
        page.set_default_timeout(3000)
        try:
            ask(how, page, trap[0])
        except Exception:
            pass
        page.wait_for_timeout(300)
    assert trap[1] == []


@pytest.mark.parametrize("how", ["urllib", "http.client", "socket", "create_connection"])
def test_python_reaches_nothing_outside(trap, how):
    port = int(trap[0].rsplit(":", 1)[1])
    try:
        if how == "urllib":
            urllib.request.urlopen(trap[0], timeout=2).read()
        elif how == "http.client":
            line = http.client.HTTPConnection(OUTSIDE, port, timeout=2)
            line.request("GET", "/")
            line.getresponse().read()
        else:
            line = socket.create_connection((OUTSIDE, port), 2) if how == "create_connection" else socket.socket()
            if how == "socket":
                line.settimeout(2)
                line.connect((OUTSIDE, port))
            line.sendall(b"GET / HTTP/1.0\r\n\r\n")
            line.recv(100)
            line.close()
    except Exception:
        pass
    assert trap[1] == []


IN_ANOTHER_PROCESS = {
    "browser": "from hireloop.browser import open_page\nwith open_page() as p:\n p.goto({t!r})",
    "request": "from hireloop.browser import open_page\nwith open_page() as p:\n p.request.get({t!r})",
    "urllib": "import hireloop.agent, urllib.request\nurllib.request.urlopen({t!r}, timeout=3).read()",
}


@pytest.mark.parametrize("env", ["inherited", "copied"])
@pytest.mark.parametrize("what", sorted(IN_ANOTHER_PROCESS))
def test_a_process_a_test_starts_reaches_nothing_outside(trap, what, env):
    """As test_app_ends and test_real_person start theirs: with the environment as it is, or a copy of it."""
    given = {} if env == "inherited" else {"env": os.environ | {"PYTHONPATH": str(ROOT)}}
    subprocess.run([sys.executable, "-c", IN_ANOTHER_PROCESS[what].format(t=trap[0])], cwd=ROOT, timeout=60,
                   capture_output=True, **given)
    assert trap[1] == []


@pytest.mark.tries("example.com")
def test_no_name_is_looked_up_outside():
    """public_address() and link_problem() ask the name service about the host: that is a call as well."""
    with pytest.raises(Exception):
        socket.getaddrinfo("example.com", 443)


@pytest.mark.tries("the claude command")
def test_the_ai_is_never_called_by_accident(tmp_path, monkeypatch):
    """The trap is a made-up claude command, first on the PATH: without the guard it runs and leaves a mark."""
    from hireloop import ai
    mark = tmp_path / "called"
    if os.name == "nt":
        (tmp_path / "claude.cmd").write_text(f'@echo x> "{mark}"\n')
    else:
        (tmp_path / "claude").write_text(f'#!/bin/sh\necho x > "{mark}"\n')
        (tmp_path / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    assert Path(ai._find_cli()[0]).parent == tmp_path  # never the real one
    try:
        ai._ask_cli("s", "[]", 10)
    except ConnectionError:
        pass
    assert not mark.exists()
    assert "the claude command" in netguard.tried


def test_this_pc_stays_reachable(home):
    with open_page() as page:
        page.goto(home[0])
        assert page.locator("p").inner_text() == "here"
        assert page.request.get(home[0]).ok
    assert urllib.request.urlopen(home[0], timeout=3).status == 200
    assert len(home[1]) >= 3


def test_a_page_answered_by_the_test_itself_still_works():
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body="<p>made up</p>", content_type="text/html"))
        page.goto("https://jobs.example.test/1")
        assert page.locator("p").inner_text() == "made up"
