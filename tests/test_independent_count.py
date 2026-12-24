"""Red test for the independent count (ini-51r.43): ten kinds of field, a person counts TEN.

Copy into tests/. A field the reader does not list must still be named ("could not read") and the run never ready.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import agent, ai
from hireloop.browser import open_page

# name -> markup. Each question carries its own word ("Zq1".."Zq10") so that any mention of it can be found.
FIELDS = {
    "Zq1": '<label for=a>Zq1 First name *</label><input id=a required>',
    "Zq2": '<label for=b>Zq2 Tell us more *</label><textarea id=b required></textarea>',
    "Zq3": '<label for=c>Zq3 Office *</label><select id=c required><option value="">-</option><option>North</option></select>',
    "Zq4": '<div><p>Zq4 Pick one *</p><input type=radio name=d id=d1 required><label for=d1>Red</label>'
           '<input type=radio name=d id=d2><label for=d2>Blue</label></div>',
    "Zq5": '<label><div role=checkbox aria-checked=false tabindex=0><input type=checkbox name=e tabindex=-1 '
           'style="position:absolute;opacity:0;width:1px;height:1px"></div><span>*</span><span>Zq5 I consent to the '
           'processing of my personal data.</span></label>',
    "Zq6": '<p id=fl>Zq6 Open to travel? *</p><button type=button role=switch aria-checked=false aria-labelledby=fl>off</button>',
    "Zq7": '<div id=gl>Zq7 Why us? *</div><div role=textbox contenteditable=true aria-labelledby=gl aria-required=true '
           'style="border:1px solid;min-height:2em"></div>',
    "Zq8": '<div id=hl>Zq8 Notice period *</div><div role=combobox tabindex=0 aria-labelledby=hl aria-expanded=false>Choose</div>',
    "Zq9": '<div id=host></div><script>document.getElementById("host").attachShadow({mode:"open"}).innerHTML='
           '"<label for=s>Zq9 Nickname *</label><input id=s required>"</script>',
    "Zq10": '<div><span>Zq10 Your resume *</span><button type=button onclick="f.click()">Attach</button>'
            '<input type=file id=f style="display:none" required></div>',
}


@pytest.fixture(scope="module")
def page():
    with open_page() as page:
        yield page


def apply(page, tmp_path, monkeypatch, body):
    monkeypatch.setattr(ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "options": {}, "meaning": {"meaning": "unknown"}} for q in json.loads(kw["prompt"])["questions"]]})
    html = f"<form><p>* required</p>{body}<button type=submit>Submit application</button></form>".encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        end = agent.run(page, f"http://127.0.0.1:{server.server_port}/c/jobs/1", cache_dir=tmp_path / "cache",
                        profile_path="profiles/test.json", runs_dir=tmp_path / "runs")
    finally:
        server.shutdown()
        server.server_close()
    log = (tmp_path / "runs" / f"{end['run_id']}.jsonl").read_text(encoding="utf-8").lower()
    steps = [json.loads(line) for line in log.splitlines()]
    named = json.dumps([s for s in steps if s.get("event") in ("step", "run_end")])  # not the prompt we sent
    return end, named


@pytest.mark.parametrize("word", list(FIELDS))
def test_every_field_a_person_counts_is_named_in_the_run(page, tmp_path, monkeypatch, word):
    end, named = apply(page, tmp_path, monkeypatch, FIELDS[word])
    assert (word.lower() + " ") in named, f"{word} is on the page and in no step of the run"
    assert end["outcome"] != "ready"


def test_all_ten_together(page, tmp_path, monkeypatch):
    end, named = apply(page, tmp_path, monkeypatch, "".join(f"<div>{v}</div>" for v in FIELDS.values()))
    missing = [w for w in FIELDS if (w.lower() + " ") not in named]
    assert not missing, f"a person counts 10; not named: {missing}"
    assert end["outcome"] != "ready"
