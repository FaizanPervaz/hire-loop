"""A changed form repairs itself (ini-51r.9), on the practice portal: learn it, change it, run it twice more.

The form is read afresh each run and what was learned is kept by the question's wording, so a moved
field or a changed control costs nothing, a reworded question costs one short call for itself only,
and a legal question reworded into another one is never answered from what was learned.
The AI is scripted; no model is called.
"""

import json
import threading
from pathlib import Path

import pytest

from experiments.local_portal import make_server
from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]
FIRST = (("full name", "full_name"), ("email", "email"), ("pronoun", "pronouns"), ("where do you", "current_location"),
         ("when could", "start_date"), ("salary", "salary_expectation"), ("why", "why_company"), ("upload", "resume"),
         ("travel", "custom"))
JOINING = "How soon are you able to join us?"


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


class Portal:
    def __init__(self, page, tmp_path, monkeypatch):
        self.page, self.tmp, self.asked = page, tmp_path, []
        monkeypatch.setattr(agent.ai, "ask", self.ask)
        data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
        data["facts"]["current_location"] = "Seattle, Washington, United States"
        data["facts"]["resume"] = str(ROOT / data["facts"]["resume"])
        self.profile = tmp_path / "profile.json"
        self.profile.write_text(json.dumps(data), encoding="utf-8")
        self.port = 0

    def ask(self, **kwargs):
        sent = json.loads(kwargs["prompt"])
        if kwargs["purpose"] == "layout":
            return {"n": next(c["n"] for c in sent["controls"] if "want" in c["name"])}
        if isinstance(sent, dict) and "questions" in sent:  # the first run's full call
            self.asked += [q["label"] for q in sent["questions"]]
            return {"answers": [{"n": q["n"], "options": {}, "meaning": {
                "meaning": next((name for word, name in FIRST if word in q["label"].lower()), "unknown")}}
                for q in sent["questions"]]}
        items = sent if isinstance(sent, list) else sent.get("q", [])
        self.asked += [item[0] for item in items]
        return {"a": [next((n for n, choice in enumerate(item[1], 1) if "start" in str(choice).lower()), 0)
                      for item in items]}

    def run(self, *changes):
        server = make_server(self.port, str(self.tmp / "requests.jsonl"), changes)
        self.port = server.server_port  # the same address each time: the same portal
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.asked = []
        try:
            end = agent.run(self.page, f"http://127.0.0.1:{self.port}/jobs/backend", cache_dir=self.tmp / "cache",
                            runs_dir=self.tmp / "runs", profile_path=self.profile)
        finally:
            server.shutdown()
            server.server_close()
        lines = read_run(self.tmp / "runs" / f"{end['run_id']}.jsonl")[0]
        filled = {x["detail"].get("label", x["target"]).rstrip(" *"): x["detail"].get("actual")
                  for x in lines if x["event"] == "step" and x["kind"] == "fill" and x["ok"]}
        return end, filled


@pytest.fixture
def portal(page, tmp_path, monkeypatch):
    site = Portal(page, tmp_path, monkeypatch)
    first, _ = site.run()
    assert first["outcome"] == "ready", first["reason"]
    return site


@pytest.mark.parametrize("change", ["move", "control", "extra-page"])
def test_a_moved_field_a_new_control_and_a_new_page_cost_nothing(portal, change):
    for _ in range(2):
        end, filled = portal.run(change)
        assert (end["outcome"], end["reason"]) == ("ready", None)
        assert portal.asked == [] and filled["When could you start?"] == "Within 2 weeks"


def test_a_reworded_question_costs_one_call_for_itself_and_then_nothing(portal):
    end, filled = portal.run("rename")
    assert portal.asked == [f"{JOINING} *"] or portal.asked == [JOINING], portal.asked
    assert (end["outcome"], end["reason"]) == ("ready", None) and filled[JOINING] == "Within 2 weeks"
    end, filled = portal.run("rename")
    assert portal.asked == [] and filled[JOINING] == "Within 2 weeks"


def test_a_legal_question_reworded_into_another_is_asked_anew_never_healed(portal):
    box = """() => { const hold = [...document.querySelectorAll('fieldset, label, .field, div, p')]
        .filter(e => e.textContent.includes('need a visa') && e.querySelector('input, select')).pop();
      return !hold ? 'NOT FOUND' : [...hold.querySelectorAll('input, select')]
        .map(c => /radio|checkbox/.test(c.type) ? (c.checked ? 'CHECKED ' + c.value : '') : c.value).join('') }"""
    for number in (1, 2):
        end, filled = portal.run("legal-reword")
        assert end["outcome"] == "needs_person" and "need a visa" in end["reason"]
        assert not any("visa to work" in label for label in filled), "no answer was carried over"
        assert portal.page.evaluate(box) == "", "the box is left empty for the person"
        # A required question nobody has read is read, once: what the reading says never answers it.
        assert sum("need a visa" in label for label in portal.asked) == (1 if number == 1 else 0), portal.asked
