"""A question the AI could not place is read once more after the reading changes, and only then (ini-51r.46)."""

import json

from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run

QUESTION = '<label for="a">Which zorp tool do you like?*</label><input id="a" required>'


def test_an_unknown_is_read_once_per_version_of_the_reading(tmp_path, monkeypatch):
    calls = []

    def ask(**call):
        sent = json.loads(call["prompt"])
        calls.append(call["purpose"])
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)

    def visit(company, more):
        calls.clear()
        with open_page() as page:
            body = (f'<title>Engineer at {company}</title><form><label for="first_name">First Name*</label>'
                    f'<input id="first_name" required>{more}<button>Submit application</button></form>')
            page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache",
                            runs_dir=tmp_path / "runs", profile_path="profiles/test.json")
        lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
        return len(calls), [x["reason"] for x in lines if x["event"] == "read_again"]

    visit("acme", "")  # the site is known from here
    assert visit("other", QUESTION) == (1, [])  # a first reading is not a second one
    assert visit("other", QUESTION) == (0, [])
    monkeypatch.setattr(agent, "UNDERSTAND", agent.UNDERSTAND + " (a later release)")
    assert visit("other", QUESTION) == (1, ["read again after update"])
    assert visit("other", QUESTION) == (0, [])
    assert visit("other", QUESTION) == (0, [])
