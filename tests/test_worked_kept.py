"""What was worked out is kept: the second visit of a form asks the AI for nothing (ini-51r.46, arch W1)."""

import json

import pytest

from hireloop import agent
from hireloop.app import home
from hireloop.browser import open_page

LINES = [{"n": 1, "text": "Built a WebSocket feed in Python for 40 traders", "kind": "job", "not_done": False}]
TEXT = "I built a WebSocket feed in Python for 40 traders."
JOB = ('<script type="application/ld+json">{"@type":"JobPosting","title":"Engineer",'
       '"hiringOrganization":{"name":"%s"}}</script><title>Engineer at %s</title>')
FORM = ('<form><label for="first_name">First Name*</label><input id="first_name" required>'
        '<label for="w">Describe one thing you built*</label><textarea id="w" required></textarea>'
        '<label for="z">What is your favourite tool?*</label><input id="z" required>'
        '<button>Submit application</button></form>')


def visit(tmp_path, monkeypatch, company="Acme", lines=LINES, fail=False):
    """One run of the form with a stand-in AI; returns the calls made to work out, and the two boxes."""
    calls = []

    def ask(**call):
        if not call["purpose"].startswith("essay"):
            return {"answers": [{"n": q["n"], "meaning": {"meaning": "experience_story" if "built" in q["label"]
                                                          else "custom"}, "options": {}}
                                for q in json.loads(call["prompt"])["questions"]]}
        calls.append(1)
        if fail:
            raise agent.ai.AIError("timeout")
        if '"claim"' in call["prompt"]:
            return {"ok": [True] * call["prompt"].count('"claim"'), "private": [False] * call["prompt"].count('"claim"')}
        return {"drafts": [{"q": q["q"], "sentences": [{"text": TEXT, "lines": [1]}]}
                           for q in json.loads(call["prompt"])["questions"] if "built" in q["question"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: lines)
    if not (tmp_path / "profile.json").exists():
        person = home.new_profile(True)
        person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
        home.save_profile(tmp_path, person)
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=JOB % (company, company) + FORM, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path=tmp_path / "profile.json", private=True)
        boxes = (page.locator("#w").input_value(), page.locator("#z").input_value())
    return len(calls), boxes, end


def test_the_second_and_third_visit_cost_nothing(tmp_path, monkeypatch):
    calls, boxes, _ = visit(tmp_path, monkeypatch)
    assert calls == 2 and boxes == (TEXT, "")
    for _ in range(2):
        calls, boxes, end = visit(tmp_path, monkeypatch)
        assert calls == 0 and boxes == (TEXT, ""), end["reason"]
    assert end["worked_out"] == 1


def test_an_answer_that_rests_on_the_cv_alone_serves_another_company(tmp_path, monkeypatch):
    visit(tmp_path, monkeypatch)
    calls, boxes, _ = visit(tmp_path, monkeypatch, company="Other")
    assert calls == 0 and boxes == (TEXT, "")


def test_a_changed_line_asks_again_once(tmp_path, monkeypatch):
    visit(tmp_path, monkeypatch)
    changed = [LINES[0] | {"text": "Built a WebSocket feed in Python for 40 traders and ran it"}]
    assert visit(tmp_path, monkeypatch, lines=changed)[0] == 2
    assert visit(tmp_path, monkeypatch, lines=changed)[0] == 0


def test_a_call_that_failed_keeps_nothing(tmp_path, monkeypatch):
    visit(tmp_path, monkeypatch, fail=True)
    calls, boxes, _ = visit(tmp_path, monkeypatch)
    assert calls == 2 and boxes[0] == TEXT


def test_what_is_kept_goes_with_the_persons_data():
    assert "worked.json" in home.OURS and "worked.json.tmp" in home.OURS


def test_two_boxes_with_the_same_words_each_keep_their_own_entry(tmp_path, monkeypatch):
    """arch W3: the end screen showed the second text for both."""
    twice = FORM.replace("<button>", '<label for="w2">Describe one thing you built*</label><textarea id="w2" required>'
                                     "</textarea><button>")
    monkeypatch.setitem(globals(), "FORM", twice)
    _, _, end = visit(tmp_path, monkeypatch)
    kept = json.loads((tmp_path / "runs" / end["run_id"] / "drafts.json").read_text(encoding="utf-8"))
    assert len(kept) == 2 and len({key.rsplit("|", 1)[1] for key in kept}) == 2


ABOUT = ("We build real-time speech services for call centres. You will design streaming systems, care about "
         "latency and work closely with the teams that answer our customers every day.")


@pytest.mark.parametrize("where", ["above the form", "in the posting data", "before Apply"])
def test_the_job_text_is_what_is_said_about_the_job_never_the_form(tmp_path, monkeypatch, where):
    """qa1's E2E and arch: the title and the form's labels were all that reached the call."""
    posting = {"@type": "JobPosting", "title": "Engineer", "hiringOrganization": {"name": "Acme"}}
    if where == "in the posting data":
        posting["description"] = f"<p>{ABOUT}</p>"
    head = f'<script type="application/ld+json">{json.dumps(posting)}</script><title>Engineer at Acme</title>'
    form = FORM
    if where == "above the form":
        body = head + f"<p>{ABOUT}</p>" + form
    elif where == "before Apply":
        body = head + (f'<div id="job"><p>{ABOUT}</p><button type="button" onclick="job.remove(); '
                       f'slot.innerHTML = t.innerHTML">Apply</button></div><div id="slot"></div><template id="t">{form}</template>')
    else:
        body = head + form
    seen = []

    def ask(**call):
        if call["purpose"].startswith("essay"):
            if '"claim"' not in call["prompt"]:
                seen.append(json.loads(call["prompt"])["job_page"]["text"])
            return {"drafts": []}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "custom"}, "options": {}}
                            for q in json.loads(call["prompt"])["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: LINES)
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person)
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
        agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                  profile_path=tmp_path / "profile.json", private=True)
    assert seen and "real-time speech services" in seen[0], seen
    assert "Describe one thing you built" not in seen[0] and "Submit application" not in seen[0]


@pytest.mark.parametrize("said, called", [("", False), ("Apply now.", False), ("San Francisco, California, United States", False),
                                          ("This role designs streaming services.", True), (ABOUT, True)],
                         ids=["nothing said", "apply now", "a place", "one sentence", "a description"])
def test_no_call_only_for_why_when_nothing_is_said_of_the_company(tmp_path, monkeypatch, said, called):
    calls = []

    def ask(**call):
        if call["purpose"].startswith("essay"):
            calls.append(1)
            return {"drafts": []}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "why_company"}, "options": {}}
                            for q in json.loads(call["prompt"])["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: LINES)
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person)
    body = (JOB % ("Acme", "Acme") + f"<p>{said}</p>"
            '<form><label for="w">What excites you about us?*</label><textarea id="w" required></textarea>'
            "<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
        agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                  profile_path=tmp_path / "profile.json", private=True)
    assert bool(calls) is called
