"""The baseline on the local form copy, with scripted AI replies. No model is called."""

import hashlib
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments import token_split
from experiments.local_form import PATH
from experiments.local_form.__main__ import make_server
from hireloop import ai, baseline, profile as profiles
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.types import Field, Locator, Option

TOKENS = {"input_tokens": 100, "cache_read_tokens": 0, "cache_write_tokens": 0, "output_tokens": 20}


@pytest.fixture(scope="module")
def page():
    with open_page() as page:
        yield page


def apply(page, tmp_path, monkeypatch, reply, changes=()):
    """Run the baseline; ``reply(view)`` gives the actions for each step."""
    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", lambda system, prompt, timeout_s, lean=True: ai._Result(
        None, dict(TOKENS), 0.01, json.dumps({"actions": reply(json.loads(prompt)["page"])})))
    server = make_server(changes, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        end = baseline.run(page, f"http://127.0.0.1:{server.server_port}{PATH}",
                           profile_path="profiles/test.json", runs_dir=tmp_path)
    finally:
        server.shutdown()
        server.server_close()
    return end, read_run(tmp_path / f"{end['run_id']}.jsonl")[0]


def fill_required(view):
    actions = []
    for field in view["fields"]:
        if not field["required"] or field["value"] not in ("", [], None):
            continue
        value = field.get("options", ["Jordan"])[0]
        if field["control"] == "file":
            value = "resume"
        elif field["label"].startswith("Phone"):
            value = "+1 415 555 0132"
        actions.append({"do": "fill", "field": field["field"], "value": value})
    if actions:
        return actions
    return [{"do": "next"}] if "Next" in view["buttons"] else [{"do": "done"}]


@pytest.mark.parametrize("changes", [(), ("extra-page",)])
def test_it_fills_the_form_and_stops_before_submit(page, tmp_path, monkeypatch, changes):
    end, lines = apply(page, tmp_path, monkeypatch, fill_required, changes)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert end["success"]["submit_not_pressed"] and end["ai_calls"] >= 2
    assert lines[0]["event"] == "run_start" and lines[0]["agent"] == "baseline"
    assert all(x["purpose"] == "baseline_step" for x in lines if x["event"] == "ai_call")
    parts, output, used, left = token_split.totals(tmp_path)
    assert (used, left, output) == (end["ai_calls"], 0, 20 * end["ai_calls"])
    assert sum(parts.values()) == pytest.approx(100 * used) and parts["page"] > 0


@pytest.mark.parametrize("action", [{"do": "fill", "field": 999, "value": "x"}, {"do": "next"}, {"do": "fill"}])
def test_invalid_actions_end_the_run_without_progress(page, tmp_path, monkeypatch, action):
    end, _ = apply(page, tmp_path, monkeypatch, lambda view: [action])
    assert (end["outcome"], end["reason"], end["ai_calls"]) == ("failed", "no progress", 2)


def test_the_step_cap_ends_a_loop(page, tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, "MAX_STEPS", 3)
    end, _ = apply(page, tmp_path, monkeypatch,
                   lambda view: [{"do": "fill", "field": 0, "value": "Jordan"}])
    assert (end["outcome"], end["reason"], end["ai_calls"]) == ("failed", "step cap reached", 3)


def test_a_long_list_is_searched_not_sent(page, tmp_path, monkeypatch):
    from hireloop import agent

    monkeypatch.setattr(agent, "MAX_OPTIONS", 2)
    seen = []

    def reply(view):
        seen.append(view)
        field = next(f for f in view["fields"] if f.get("long_list"))
        assert "options" not in field
        return [{"do": "search", "field": field["field"], "value": "united"}] if len(seen) == 1 else [{"do": "stop"}]

    end, lines = apply(page, tmp_path, monkeypatch, reply)
    second = json.loads([x for x in lines if x["event"] == "ai_call"][1]["prompt"])
    assert second["history"][0]["result"].startswith("matches: United States")
    assert end["outcome"] == "needs_person"


def test_the_model_can_only_name_the_listed_actions(page, tmp_path, monkeypatch):
    end, _ = apply(page, tmp_path, monkeypatch, lambda view: [{"do": "click", "field": 0}])
    assert end["outcome"] == "failed" and end["reason"] == "ai not available: schema"
    assert end["success"]["submit_not_pressed"]


def test_nothing_that_learns_is_imported():
    from pathlib import Path

    source = Path(baseline.__file__).read_text(encoding="utf-8")
    imports = [line for line in source.splitlines() if line.startswith(("from ", "import "))]
    assert not [x for x in imports if any(n in x for n in ("cache", "repair", "scoring", "meanings", "bandit"))]


def stub(page, **parts):
    """A Baseline on a blank page, with the parts under test replaced."""
    agent = baseline.Baseline(page, "https://example.com", profiles.load("profiles/test.json"),
                              Path("profiles/test.json"), SimpleNamespace(write=lambda *a, **k: None))
    agent.frame = None
    for name, value in parts.items():
        setattr(agent, name, value)
    return agent


def field(control="text", help=""):
    return Field(key="k", label="Q", control=control, section="", required=True,
                 options=(Option("A"), Option("B")) if control == "multiselect" else (), options_complete=True,
                 locators=(Locator("id", "q"),), frame=(), help=help)


def test_help_text_is_sent_when_there_is_some(page):
    page.set_content("<p>form</p>")
    for text in ("Select all that apply.", ""):
        agent = stub(page, read=lambda job: [field(help=text)], list_options=lambda job, f: f, current=lambda f: "",
                     marked_check=lambda f: False)  # the field is made up: there is no box on the page to look at
        item = agent.observe(None)[1]["fields"][0]
        assert item.get("help") == (text or None)


def test_every_answer_section_of_the_profile_is_sent_and_done_fields_are_not_resent(page, tmp_path, monkeypatch):
    seen = []

    def reply(view):
        seen.append(view)
        return fill_required(view)

    end, lines = apply(page, tmp_path, monkeypatch, reply)
    prompts = [json.loads(x["prompt"]) for x in lines if x["event"] == "ai_call"]
    sections = set(json.loads(Path("profiles/test.json").read_text(encoding="utf-8"))) - {"schema", "id", "fictional"}
    assert {("answer_book" if name == "saved_answers" else name) for name in prompts[0]["profile"]} == sections
    with_options = [f["field"] for f in seen[0]["fields"] if f["required"] and "options" in f]
    assert with_options and not any("options" in seen[1]["fields"][n] for n in with_options)
    assert all("value" not in h for h in prompts[1]["history"] if h["result"] == "ok")


@pytest.mark.parametrize("shown, expected", [(["A", "B"], "ok"), (["A"], "readback differs")])
def test_a_second_pick_in_a_multiselect_is_not_a_failure(page, shown, expected):
    agent = stub(page, fill=lambda f, answer, option: (False, "open_then_pick", [option.label], shown))
    assert agent.act({"do": "fill", "field": 0, "value": "B"}, [field("multiselect")]) == expected
    assert list(agent.results.values()) == [expected == "ok"]


@pytest.mark.parametrize("ticked, expected", [(True, "still ticked"), (False, "ok")])
def test_a_box_set_to_no_reports_what_the_box_shows(page, ticked, expected):
    agent = stub(page)
    agent.controls.read = lambda control, spec, frame: ticked
    assert agent.act({"do": "fill", "field": 0, "value": "no"}, [field("checkbox")]) == expected
    assert not agent.results  # the agent ignores a box it did not tick; so does the check


def test_it_gets_the_cv_lines_and_the_job_text_our_agent_gets(page, tmp_path, monkeypatch):
    """arch Z1: it had neither, so it could write nothing our agent writes: an unfair comparison."""
    home = tmp_path / "home"
    home.mkdir()
    person = json.loads(Path("profiles/test.json").read_text(encoding="utf-8"))
    (home / "profile.json").write_text(json.dumps(person), encoding="utf-8")
    (home / "cv.pdf").write_bytes(b"%PDF invented")
    lines = [{"n": 0, "text": "Built the booking site at Northwind", "kind": "job", "not_done": False},
             {"n": 1, "text": "Would like to learn Kubernetes", "kind": "job", "not_done": True},
             {"n": 2, "text": "Robin Example, Seattle", "kind": "other", "not_done": False}]
    (home / "cv.lines.json").write_text(json.dumps(
        {"sha256": hashlib.sha256(b"%PDF invented").hexdigest(), "lines": lines}), encoding="utf-8")
    sent = []
    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", lambda system, prompt, timeout_s, lean=True: (sent.append(json.loads(prompt)), ai._Result(
        None, dict(TOKENS), 0.01, json.dumps({"actions": [{"do": "stop", "reason": "seen"}]})))[1])
    server = make_server((), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        end = baseline.run(page, f"http://127.0.0.1:{server.server_port}{PATH}", profile_path=home / "profile.json",
                           runs_dir=tmp_path / "runs")
    finally:
        server.shutdown()
        server.server_close()
    assert sent[0]["profile"]["cv_lines"] == [lines[0]["text"]]  # as drafts.py takes them: a kind that proves, done
    job_text = sent[0]["task"]["job_page"]
    assert len(job_text) > 20
    start = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0][0]
    assert start["given"]["cv_lines"] == 1 and start["given"]["cv_chars"] == len(lines[0]["text"])
    assert start["given"]["job_chars"] == len(job_text) and start["given"]["details"] >= 1
    assert "booking site" not in json.dumps(start) and job_text[:30] not in json.dumps(start)


def test_nothing_in_its_instructions_or_inputs_favours_our_side(page, tmp_path, monkeypatch):
    """arch on 15b9b70: it stopped at the first gap, could tick no agreement, read internal names and a longer job text."""
    from hireloop import drafts, fields
    from hireloop.app import home

    folder = tmp_path / "home"
    folder.mkdir()
    person = json.loads(Path("profiles/test.json").read_text(encoding="utf-8"))
    person["facts"] |= {"cv_is_complete": True, "prior_employers": ["Northwind"], "prior_employers_complete": True,
                        "relative_companies_complete": True}
    person["facts"].pop("relative_companies", None)
    person["consents"] = {"privacy_ack": True, "marketing_opt_in": False}
    person["work_status"] = {"US": {"authorized": True}}
    (folder / "profile.json").write_text(json.dumps(person), encoding="utf-8")
    sent, told = [], []
    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(drafts, "_JOB_CHARS", 12)
    monkeypatch.setattr(ai, "_ask_cli", lambda system, prompt, timeout_s, lean=True: (
        told.append(system), sent.append(json.loads(prompt)),
        ai._Result(None, dict(TOKENS), 0.01, json.dumps({"actions": [{"do": "stop", "reason": "seen"}]})))[2])
    server = make_server((), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        baseline.run(page, f"http://127.0.0.1:{server.server_port}{PATH}", profile_path=folder / "profile.json",
                     runs_dir=tmp_path / "runs")
    finally:
        server.shutdown()
        server.server_close()
    who = sent[0]["profile"]
    said = lambda path: home.entry_for(path).label
    assert who["facts"][said("facts.cv_is_complete")] == "Yes" and "cv_is_complete" not in json.dumps(who)
    assert who["facts"]["These are all the companies I have ever worked for: Northwind."] == "Yes"
    assert who["facts"]["I have no relative or close friend at any company."] == "Yes"
    from hireloop.countries import country_name
    assert who["work_status"][f"I am allowed to work in {country_name('US')} today."] == "Yes"
    agreed = who["consents"][said("consents.privacy_ack")]
    assert agreed["answer"] == "Yes" and agreed["means"] == home.entry_for("consents.privacy_ack").help
    assert who["consents"][said("consents.marketing_opt_in")]["answer"] == "No"
    assert len(sent[0]["task"]["job_page"]) == 12  # no longer than our agent's call gets
    assert "stop." not in told[0].split("If a required one has no fact")[1].split(".")[0]
    assert "leave it empty and fill the others" in told[0] and "profile.consents" in told[0]
