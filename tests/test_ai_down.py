"""A known site and an AI that does not answer: no further call, a true reason, read on the next visit (ini-51r.46)."""

import json

import pytest

from hireloop import agent, ai
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run

SAID = "The AI did not answer, so I did not read this question. Run it again later"
FIRST = '<label for="first_name">First Name*</label><input id="first_name" required>'
NEW = '<label for="w">Which zorp do you like?*</label><textarea id="w" required></textarea>'


@pytest.mark.parametrize("kind", ["timeout", "rate_limited", "logged_out", "bad_json"])
def test_no_further_call_and_the_next_visit_reads_it(tmp_path, monkeypatch, kind):
    calls, down = [], [True]

    def ask(**call):
        calls.append(call["purpose"])
        if down[0]:
            raise ai.AIError(kind)
        sent = json.loads(call["prompt"])
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        if call["purpose"] != "understand":
            return {"drafts": []}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: calls.append("cv") or [])
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person)

    def visit(company, more):
        with open_page() as page:
            body = f"<title>Engineer at {company}</title><form>{FIRST}{more}<button>Submit application</button></form>"
            page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache",
                            runs_dir=tmp_path / "runs", profile_path=tmp_path / "profile.json", private=True)
            name = page.input_value("#first_name")
        return end, name, view.summary(read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0])

    visit("acme", "")  # the site is known from here; no AI call is needed
    calls.clear()
    end, name, card = visit("other", NEW)
    assert name == "Robin" and end["outcome"] == "needs_person", end["reason"]
    assert set(calls) == {"understand"}, calls  # the reading (and its retry); no work-out call, no CV call
    assert [q["why"] for q in card["open"]] == [SAID]
    down[0] = False
    calls.clear()
    _, _, card = visit("other", NEW)
    assert calls[0] == "understand" and SAID not in [q["why"] for q in card["open"]], calls
