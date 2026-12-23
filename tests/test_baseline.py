"""The baseline on the local form copy, with scripted AI replies. No model is called."""

import json
import threading

import pytest

from experiments import token_split
from experiments.local_form import PATH
from experiments.local_form.__main__ import make_server
from hireloop import ai, baseline
from hireloop.browser import open_page
from hireloop.runlog import read_run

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
