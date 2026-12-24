"""Both roles of the practice portal (written by someone who had not read the agent). The AI is scripted."""

import json
import threading
from pathlib import Path

import pytest

from experiments.local_portal import make_server
from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def portal(tmp_path_factory):
    server = make_server(0, str(tmp_path_factory.mktemp("portal") / "requests.jsonl"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def unknown(**kwargs):
    if kwargs["purpose"] == "layout":  # which control opens the form
        return {"n": next(c["n"] for c in json.loads(kwargs["prompt"])["controls"] if "want" in c["name"])}
    count = kwargs["prompt"].count('"n":')
    return {"answers": [{"n": n, "meaning": {"meaning": "unknown"}, "options": {}} for n in range(count)]}


@pytest.mark.parametrize("role", ["backend", "data"])
def test_the_dropdown_is_picked_and_the_place_box_never_counts_typed_text(page, portal, tmp_path, monkeypatch, role):
    monkeypatch.setattr(agent.ai, "ask", unknown)
    end = agent.run(page, f"{portal}/jobs/{role}", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json")
    lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
    fills = {s["target"]: s for s in lines if s["event"] == "step" and s["kind"] == "fill"}
    assert fills["pronouns"]["ok"] and fills["pronouns"]["detail"]["actual"].casefold() == "they/them", end["reason"]
    assert not fills.get("where do you live now", {}).get("ok"), "no suggestion says the same: not answered"
    assert end["outcome"] != "ready" and end["success"]["submit_not_pressed"]
    where = next((page.locator(s) for s in ("#location-search",) if page.locator(s).count()), None)
    assert where is None or where.input_value() == ""


def test_a_field_hidden_from_the_reader_on_purpose_makes_the_run_not_ready(page, portal, tmp_path, monkeypatch):
    monkeypatch.setattr(agent.ai, "ask", unknown)
    real = agent.read_fields
    monkeypatch.setattr(agent, "read_fields",
                        lambda *a, **k: [f for f in real(*a, **k) if not f.label.startswith("I have read")])
    end = agent.run(page, f"{portal}/jobs/backend", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json")
    assert end["outcome"] != "ready" and not end["success"]["nothing_unread"]
    assert "could not read" in end["reason"] and "privacy notice" in end["reason"]


def test_the_place_picked_in_the_first_round_is_still_there_in_the_second(page, portal, tmp_path, monkeypatch):
    from hireloop.app.view import picked

    def reads_the_place(**kwargs):
        reply = unknown(**kwargs)
        if kwargs["purpose"] != "layout":
            for answer, question in zip(reply["answers"], json.loads(kwargs["prompt"])["questions"]):
                if question["label"].startswith("Where do you live"):
                    answer["meaning"] = {"meaning": "current_location"}
        return reply

    monkeypatch.setattr(agent.ai, "ask", reads_the_place)
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"]["current_location"] = "Seattle, Washington, United States"
    data["facts"]["resume"] = str(ROOT / data["facts"]["resume"])
    profile = tmp_path / "profile.json"
    ends, places = [], []
    for round_number in (1, 2):
        profile.write_text(json.dumps(data), encoding="utf-8")
        end = agent.run(page, f"{portal}/jobs/backend", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path=profile)
        lines = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]
        found = picked(lines)
        places.append(found.get("where do you live now"))
        data["answer_book"] = {f"{key}|jobs": value for key, value in found.items()}  # as the app carries it on
    assert places == ["Seattle, Washington, United States"] * 2
