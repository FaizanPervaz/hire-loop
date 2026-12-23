"""Scripted cases for choosing a method by record. No numbers here were measured."""

import pytest

from experiments import path_choice
from hireloop.runlog import RunLog, read_run
from hireloop.scoring import Decision, collect, decide, to_policy, wilson

STEP = ("greenhouse", "fill:combobox")


def make_run(directory, method, outcomes, ms=100, agent="experiment", control="combobox"):
    log = RunLog(directory)
    log.write("run_start", agent=agent, job={"site_type": "greenhouse"})
    for ok in outcomes:
        log.write("step", kind="fill", page=0, target="q", method=method, level=None,
                  detail={"control": control}, ok=ok, ms=ms)
    log.end(outcome="ready")


def choose(directory, current=None):
    (decision,) = decide(collect(directory), {STEP: current} if current else {})
    return decision


@pytest.mark.parametrize("successes, attempts, bound", [(5, 5, 0.57), (20, 20, 0.84), (19, 20, 0.76), (0, 0, 0.0)])
def test_wilson_lower_bound(successes, attempts, bound):
    assert wilson(successes, attempts) == pytest.approx(bound, abs=0.005)


def test_a_cheap_flaky_method_loses_to_a_proven_one(tmp_path):
    make_run(tmp_path, "type_then_pick", [True, True, False] * 6, ms=10)
    make_run(tmp_path, "open_then_pick", [True] * 20, ms=500)
    decision = choose(tmp_path, current="type_then_pick")
    assert (decision.method, decision.action) == ("open_then_pick", "demote")
    assert "20/20, lower bound 0.84" in decision.reason


def test_among_proven_methods_the_cheaper_one_is_promoted(tmp_path):
    make_run(tmp_path, "type_then_pick", [True] * 20, ms=500)
    make_run(tmp_path, "open_then_pick", [True] * 20, ms=100)
    assert choose(tmp_path, current="type_then_pick") == Decision(
        *STEP, "open_then_pick", "promote", choose(tmp_path, current="type_then_pick").reason)


def test_a_dip_in_success_asks_for_repair_when_nothing_else_is_proven(tmp_path):
    make_run(tmp_path, "type_then_pick", [True] * 18)
    assert choose(tmp_path, current="type_then_pick").action == "keep"
    make_run(tmp_path, "type_then_pick", [False, False, False])
    decision = choose(tmp_path, current="type_then_pick")
    assert (decision.method, decision.action) == (None, "repair")


def test_too_few_successes_promote_nothing(tmp_path):
    make_run(tmp_path, "open_then_pick", [True] * 5)
    decision = choose(tmp_path)
    assert (decision.method, decision.action) == (None, "none")
    assert to_policy([decision], "greenhouse") == {}


def test_only_learn_and_experiment_fills_with_a_known_method_count(tmp_path):
    make_run(tmp_path, "open_then_pick", [True] * 20, agent="hand")
    make_run(tmp_path, "open_then_pick", [True] * 20, agent="baseline")
    make_run(tmp_path, "click_submit", [True] * 20)
    make_run(tmp_path, "set_value", [True] * 20)
    assert collect(tmp_path) == {}


def test_the_same_logs_give_the_same_decisions_every_time(tmp_path):
    make_run(tmp_path, "type_then_pick", [True] * 20)
    make_run(tmp_path, "open_then_pick", [True] * 20)
    results = [decide(collect(tmp_path), {}) for _ in range(10)]
    assert all(r == results[0] for r in results)
    assert results[0][0].method == "open_then_pick"  # equal cost: by name
    assert to_policy(results[0], "greenhouse")["fill:combobox"]["method"] == "open_then_pick"


def test_the_command_writes_each_decision_and_its_reason_to_a_log(tmp_path, capsys):
    make_run(tmp_path, "open_then_pick", [True] * 20)
    before = set(tmp_path.glob("*.jsonl"))
    assert path_choice.main([str(tmp_path)]) == 0
    (new,) = set(tmp_path.glob("*.jsonl")) - before
    (step,) = [x for x in read_run(new)[0] if x["event"] == "step"]
    assert (step["kind"], step["method"], step["detail"]["action"]) == ("choose", "open_then_pick", "promote")
    assert "20/20" in step["detail"]["reason"] and "promote" in capsys.readouterr().out


def test_the_locator_a_fill_used_is_scored_as_its_own_step(tmp_path):
    log = RunLog(tmp_path)
    log.write("run_start", agent="experiment", job={"site_type": "greenhouse"})
    for _ in range(12):
        log.write("step", kind="fill", method="open_then_pick", ok=True, ms=5,
                  detail={"control": "combobox", "locator": "label"})
    log.write("step", kind="fill", method="open_then_pick", ok=True, ms=5,
              detail={"control": "combobox", "locator": "xpath"})
    log.end(outcome="ready")
    records = collect(tmp_path)
    assert list(records[("greenhouse", "find:combobox")]) == ["label"]
    assert [d.method for d in decide(records) if d.step == "find:combobox"] == ["label"]
