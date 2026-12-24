"""A known site: every required question never read is read, in one call; a reason is always true (ini-51r.46)."""

import json

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.runlog import read_run

HARMLESS = '<label for="a">Which zorp tool do you like?*</label><input id="a" required>'
SENSITIVE = ('<label for="b">Have you worked for a government zorp agency?*</label><select id="b" required>'
             '<option value="">Select</option><option>Yes</option><option>No</option></select>')
TICK = '<label><input type="checkbox" id="c" required> I have read the zorp handbook*</label>'
FORM = ('<title>Engineer at {company}</title><form><label for="first_name">First Name*</label>'
        '<input id="first_name" required>{more}<button>Submit application</button></form>')


def visit(tmp_path, monkeypatch, company, more):
    """One run at ``company`` on the same address; returns the reading calls (their questions) and the log."""
    calls = []

    def ask(**call):
        sent = json.loads(call["prompt"])
        if call["purpose"] != "understand":
            return {"drafts": []}
        if isinstance(sent, list):  # the short call
            calls.append([q for q, _ in sent])
            return {"a": [0] * len(sent)}
        calls.append([q["label"] for q in sent["questions"]])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=FORM.format(company=company, more=more), content_type="text/html"))
        end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache",
                        runs_dir=tmp_path / "runs", profile_path="profiles/test.json")
    return calls, read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]


@pytest.mark.parametrize("more, asked", [
    (HARMLESS, 1), (HARMLESS + SENSITIVE, 2), (HARMLESS + SENSITIVE + TICK, 3),
], ids=["harmless", "with a sensitive one", "with a box to tick"])
def test_a_second_company_on_a_known_site_has_every_required_question_read(tmp_path, monkeypatch, more, asked):
    visit(tmp_path, monkeypatch, "acme", "")  # the site is known from here
    calls, lines = visit(tmp_path, monkeypatch, "other", more)
    assert len(calls) == 1 and len(calls[0]) == asked, calls
    assert visit(tmp_path, monkeypatch, "other", more)[0] == []  # what was read is not bought again


def test_a_question_that_was_not_read_says_so(tmp_path, monkeypatch):
    visit(tmp_path, monkeypatch, "acme", "")
    named = HARMLESS.replace("Which zorp tool do you like?", "Does Jordan like this zorp?")
    monkeypatch.setattr(agent.Run, "carries_applicant", lambda self, field: "zorp" in field.label)
    calls, lines = visit(tmp_path, monkeypatch, "other", named)
    why = [q["why"] for q in view.summary(lines)["open"]]
    assert calls == [] and why == ["I did not read this question, so please answer it yourself"]
