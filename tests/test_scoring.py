"""Scripted cases for choosing a method by record. No numbers here were measured."""

import pytest

from experiments import path_choice
from hireloop.runlog import RunLog, read_run
from hireloop.scoring import Decision, collect, decide, to_policy, wilson

STEP = ("greenhouse", "fill:combobox")


def make_run(directory, method, outcomes, ms=100, agent="train", control="combobox"):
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
    decision = choose(tmp_path)
    assert (decision.method, decision.action) == ("open_then_pick", "promote")
    assert "20/20, lower bound 0.84" in decision.reason and "local copy" in decision.reason


@pytest.mark.parametrize("ms, expected", [(100, "open_then_pick"), (450, "type_then_pick")])
def test_a_proven_method_is_replaced_only_by_one_a_fifth_cheaper(tmp_path, ms, expected):
    make_run(tmp_path, "type_then_pick", [True] * 20, ms=500)
    make_run(tmp_path, "open_then_pick", [True] * 20, ms=ms)
    assert choose(tmp_path, current="type_then_pick").method == expected


def test_one_real_failure_keeps_the_method_and_two_ask_for_repair(tmp_path):
    make_run(tmp_path, "type_then_pick", [True] * 20)
    make_run(tmp_path, "type_then_pick", [False], agent="learn")
    assert choose(tmp_path, current="type_then_pick").action == "keep"
    make_run(tmp_path, "type_then_pick", [False], agent="learn")
    decision = choose(tmp_path, current="type_then_pick")
    assert (decision.method, decision.action) == (None, "repair")


def test_local_successes_cannot_hide_real_failures(tmp_path):
    make_run(tmp_path, "type_then_pick", [False, False], agent="learn")
    make_run(tmp_path, "type_then_pick", [True] * 40)
    make_run(tmp_path, "open_then_pick", [True] * 20, ms=900)
    decision = choose(tmp_path, current="type_then_pick")
    assert (decision.method, decision.action) == ("open_then_pick", "demote")


def test_training_failures_do_not_demote(tmp_path):
    make_run(tmp_path, "type_then_pick", [False] * 5)
    assert choose(tmp_path, current="type_then_pick").action == "keep"


def test_too_few_successes_promote_nothing(tmp_path):
    make_run(tmp_path, "open_then_pick", [True] * 5)
    decision = choose(tmp_path)
    assert (decision.method, decision.action) == (None, "none")
    assert to_policy([decision], "greenhouse") == {}


def test_only_learn_and_experiment_fills_with_a_known_method_count(tmp_path):
    make_run(tmp_path, "open_then_pick", [True] * 20, agent="hand")
    make_run(tmp_path, "open_then_pick", [True] * 20, agent="baseline")
    make_run(tmp_path, "open_then_pick", [True] * 20, agent="experiment")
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


def test_a_training_attempt_charges_only_the_arm_on_trial(tmp_path):
    log = RunLog(tmp_path)
    log.write("run_start", agent="train", job={"site_type": "greenhouse-local"})
    for learner, locator in (("find", "label"), ("fill", "label"), ("find", "xpath")):
        log.write("step", kind="fill", method="open_then_pick", ok=True, ms=5,
                  detail={"control": "combobox", "locator": locator, "learner": learner})
    log.end(outcome="ready")
    records = collect(tmp_path)
    assert sorted(records) == [("greenhouse", "fill:combobox"), ("greenhouse", "find:combobox")]
    assert len(records[("greenhouse", "find:combobox")]["label"]["train"]) == 1
    assert len(records[("greenhouse", "fill:combobox")]["open_then_pick"]["train"]) == 1
