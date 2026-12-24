"""arch: Next is not pressed while the last look says that something on this page is not the person's.

No window needed: this is every run, the app's too. The site writes a value late and puts it back. Real server on
this PC, judged by the bytes that leave.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote_plus

import pytest

from hireloop import agent
from hireloop.browser import open_page
from tests.test_agent import ROOT, calls  # noqa: F401

LATE = {
    "a consent": ('<label><input type="checkbox" id="g" name="g" value="on">I agree that my data is shared with partner companies</label>',
                  "e.checked = true", "g=on"),
    "a statement": ('<label for="g">Have you ever been convicted of a zorp offence?</label><input id="g" name="g">',
                    "e.value = 'Yes'", "g=Yes"),
    "over our answer": ('<label for="g">Are you authorized to work in the US?*</label><input id="g" name="g" required>',
                        "e.value = 'No'", "g=No"),
}


def run(tmp_path, box, late):
    sent = []

    class Handler(BaseHTTPRequestHandler):
        def page(self, number):
            script = ("<script>document.getElementById('n').addEventListener('input', () => setTimeout(() => setInterval(() => {"
                      f"const e = document.getElementById('g'); {late}; }}, 20), 900))</script>") if late else ""
            data = (f"<title>Engineer at Acme</title><form method='post' action='/two'><p>Step {number} of 2</p>"
                    f"<label for='n'>Full name*</label><input id='n' name='n' required>{box + script if number == 1 else ''}"
                    f"<button>{'Next' if number == 1 else 'Submit application'}</button></form>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.page(1)

        def do_POST(self):
            sent.append(unquote_plus(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()))
            self.page(2)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with open_page() as page:
            end = agent.run(page, f"http://127.0.0.1:{server.server_port}/one", cache_dir=tmp_path / "c",
                            runs_dir=tmp_path / "r", profile_path=ROOT / "profiles" / "test.json")
    finally:
        server.shutdown()
        server.server_close()
    return end, sent


@pytest.mark.parametrize("what", sorted(LATE))
def test_what_the_site_wrote_is_not_sent_in_the_persons_name(calls, tmp_path, what):
    box, late, bytes_ = LATE[what]
    end, sent = run(tmp_path, box, late)
    assert not any(bytes_ in body for body in sent), sent
    assert end["outcome"] != "ready"


def test_a_page_with_nothing_late_goes_on(calls, tmp_path):
    """The twin: the same form without the script is sent and ends ready on page 2."""
    end, sent = run(tmp_path, LATE["a statement"][0], "")
    assert len(sent) == 1 and end["outcome"] == "ready", end["reason"]
