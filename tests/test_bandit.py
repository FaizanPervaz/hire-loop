"""The training-only bandit, on scripted arms. Nothing here was measured."""

import pytest

from hireloop.bandit import AlwaysFirst, RoundRobin, Thompson, reward, train

ARMS = ("id", "name", "label")


def world(change_at=1000):
    """``id`` works until ``change_at``; ``label`` always works; ``name`` never does."""
    def attempt(arm, number):
        return arm == "label" or (arm == "id" and number < change_at), 0, 0.1
    return attempt


def failures(history):
    return sum(not h["ok"] for h in history)


def test_reward_is_readback_minus_a_small_cost():
    assert reward(True, 0, 0) == 1
    assert reward(True, 1000, 2) == pytest.approx(1 - 0.1 - 0.02)
    assert reward(False, 0, 1) == pytest.approx(-0.01)


def test_the_same_seed_gives_the_same_choices():
    runs = [train(Thompson(ARMS, seed=7), world(30), 60) for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]
    assert train(Thompson(ARMS, seed=8), world(30), 60) != runs[0]


def test_it_leaves_an_arm_that_stops_working():
    history = train(Thompson(ARMS, seed=1), world(30), 90)
    assert [h["arm"] for h in history[-20:]].count("label") >= 17
    assert failures(history) < failures(train(AlwaysFirst(ARMS), world(30), 90))
    assert failures(history) < failures(train(RoundRobin(ARMS), world(30), 90))


def test_baselines_do_what_their_names_say():
    assert [h["arm"] for h in train(AlwaysFirst(ARMS), world(), 3)] == ["id"] * 3
    assert [h["arm"] for h in train(RoundRobin(ARMS), world(), 4)] == ["id", "name", "label", "id"]


def test_the_agent_never_imports_the_bandit():
    from pathlib import Path

    package = Path(__file__).parent.parent / "hireloop"
    users = [p.name for p in package.glob("*.py") if p.name != "bandit.py" and "bandit" in p.read_text(encoding="utf-8")]
    assert users == []


def test_no_arms_is_refused():
    with pytest.raises(ValueError):
        Thompson((), seed=1)


def test_the_comparison_runs_on_the_local_copy_and_logs_every_attempt(tmp_path):
    import json

    from experiments import bandit_compare
    from hireloop.runlog import read_run
    from hireloop.scoring import collect

    path = bandit_compare.run(tmp_path / "runs", tmp_path / "out", phase=6, seeds=(1,), kinds=("find",))
    results = json.loads(path.read_text(encoding="utf-8"))["results"]
    first_id = {r["policy"]: r for r in results if r["arms"][0] == "id"}
    assert first_id["always_first"]["failed"] == 6 and len(results) == 6
    lines, _ = read_run(tmp_path / "runs" / f"{first_id['thompson']['run_id']}.jsonl")
    assert sum(x["event"] == "step" for x in lines) == 12 and lines[0]["agent"] == "train"
    assert list(collect(tmp_path / "runs")) == [("greenhouse", "find:combobox")]
    assert "find first=id always_first: failed 6.0" in bandit_compare.table(results)


def test_an_arm_that_fills_the_neighbouring_field_scores_nothing():
    """Readback through the same locator would call it correct."""
    import threading

    from experiments import bandit_compare
    from experiments.local_form import AUTHORIZED, PATH, SPONSORSHIP
    from experiments.local_form.__main__ import make_server
    from hireloop.browser import open_page
    from hireloop.controls import Controls

    server = make_server((), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with open_page() as page:
            page.goto(f"http://127.0.0.1:{server.server_port}{PATH}")
            controls = Controls(page, timeout_ms=1500)
            wrong = [{"by": "id", "value": SPONSORSHIP}]
            label = page.locator(f'[id="{SPONSORSHIP}"]').get_attribute("data-options")
            picked = controls.open_then_pick(wrong, __import__("json").loads(label)[0])
            assert controls.read("combobox", wrong) == picked
            assert not bandit_compare.holds_only(page, AUTHORIZED, picked)
            assert bandit_compare.holds_only(page, SPONSORSHIP, picked)
    finally:
        server.shutdown()
        server.server_close()
