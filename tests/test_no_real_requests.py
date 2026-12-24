"""The guard, one proof for each way out, against a trap: a server on 127.0.0.2.

That address never leaves this PC, but it is neither 127.0.0.1 nor localhost, so it has to be refused
like any outside host; without a guard the trap is hit. (The idea is arch's.)
"""

import socket
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import netguard
from hireloop.browser import open_page

OUTSIDE = "127.0.0.2"
pytestmark = pytest.mark.tries(OUTSIDE)


@pytest.fixture
def trap():
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((OUTSIDE, 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://{OUTSIDE}:{server.server_port}", hits
    server.shutdown()
    server.server_close()


def test_the_browser_reaches_nothing_outside(trap):
    with open_page() as page:
        with pytest.raises(Exception):
            page.goto(trap[0] + "/open", timeout=5000)
        page.wait_for_timeout(300)
    assert trap[1] == [] and OUTSIDE in netguard.tried


def test_pythons_own_sockets_reach_nothing_outside(trap):
    with pytest.raises(Exception, match="nothing may leave"):
        urllib.request.urlopen(trap[0], timeout=2)
    assert trap[1] == [] and netguard.tried == [OUTSIDE]


def test_playwrights_requests_reach_nothing_outside_even_where_the_error_is_swallowed(trap):
    with open_page() as page:
        for ask in (page.request.get, page.context.request.get):
            try:
                ask(trap[0])
            except Exception:
                pass  # as the agent does
    assert trap[1] == [] and netguard.tried == [OUTSIDE, OUTSIDE]


def test_a_process_a_test_starts_with_its_own_environment_is_closed_too(trap):
    code = f"import hireloop.agent, urllib.request\nurllib.request.urlopen({trap[0]!r}, timeout=3)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                          env=__import__("os").environ | {"PYTHONPATH": "."})
    assert trap[1] == [] and done.returncode != 0 and "nothing may leave" in done.stderr


def test_the_claude_command_is_not_started():
    with pytest.raises(ConnectionError):
        subprocess.run(["claude", "--version"], capture_output=True)
    netguard.tried.clear()


def test_a_name_lookup_is_refused_and_noted():
    with pytest.raises(socket.gaierror):
        socket.getaddrinfo("example.com", 443)
    assert netguard.tried == ["example.com"]
    netguard.tried.clear()
