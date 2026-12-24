"""arch: however the page sends after the person's press, "not sent" and "nothing left" are never said, and it leaves once."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
from hireloop import handover
from hireloop.browser import open_page, send_barrier

THANKS = "<p>Thank you for applying.</p>"
DATA = "encodeURIComponent(document.getElementById('n').value)"
WAYS = {
    "beacon": f"navigator.sendBeacon('/take', {DATA})",
    "get by fetch": f"fetch('/take?n=' + {DATA})",
    "image": f"new Image().src = '/take?n=' + {DATA}",
    "script (jsonp)": f"const s = document.createElement('script'); s.src = '/take?n=' + {DATA}; document.head.append(s)",
    "socket": f"const w = new WebSocket('ws://' + location.host + '/take'); w.onopen = () => w.send({DATA})",
    "worker": f"new Worker(URL.createObjectURL(new Blob(['fetch(\"' + location.origin + '/take\", {{method: \"POST\", mode: \"no-cors\", body: \"' + {DATA} + '\"}})'])))",
    "get form in a new tab": "const f = document.forms[0]; f.method = 'get'; f.action = '/take'; f.target = '_blank'; f.submit()",
    "post form in a hidden frame": "const i = document.createElement('iframe'); i.name = 'up'; i.hidden = true; document.body.append(i);"
                                   "const f = document.forms[0]; f.method = 'post'; f.action = '/take'; f.target = 'up'; f.submit()",
    "put by fetch": f"fetch('/take', {{method: 'PUT', body: {DATA}}})",
}


@pytest.fixture
def site():
    seen = {"page": "", "took": []}

    class Handler(BaseHTTPRequestHandler):
        def any(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
            if self.path.startswith("/take"):
                seen["took"].append((self.command, self.path + " " + body, self.headers.get("Upgrade")))
            data = (THANKS if self.path.startswith("/take") else seen["page"]).encode()
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(data)))
            self.end_headers(); self.wfile.write(data)
        do_GET = do_POST = do_PUT = any
        def log_message(self, *a): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/f"
    yield seen
    server.shutdown(); server.server_close()


@pytest.mark.parametrize("way", WAYS)
def test_after_a_press_that_sent_it_is_never_called_not_sent(site, tmp_path, way):
    site["page"] = ('<form><input id="n" name="n" value="Quillon"><input type="email" name="e" value="q@example.com"><button id="go" type="button">Submit application</button></form>'
                    f"<script>document.getElementById('go').onclick = () => {{ {WAYS[way]} }}</script>")
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.goto(site["url"])
        said = handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: True,
                                  at_window=lambda p: (p.locator("#go").click(), p.wait_for_timeout(1200)))
    print("RESULT", way, "| took", [(m, p[:40], u) for m, p, u in site["took"]], "| said", said)
    if site["took"]:
        assert said in (handover.SENT, handover.CANNOT_TELL)
        assert len(site["took"]) == 1


def test_a_press_that_sends_nothing_on_the_same_form_is_said_as_that(site, tmp_path):
    """The counterpart: this form is seen as standing, so the answers above come from what left."""
    site["page"] = ('<form><input id="n" name="n"><input type="email" name="e"><button id="go" type="button">Submit application'
                    '</button></form>')
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.goto(site["url"])
        assert handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: True, at_window=lambda p: (
            p.locator("#go").click(), p.wait_for_timeout(800))) == handover.PRESSED
