"""Tests for the report command."""

import pytest

from hireloop import cli
from hireloop.report import summarise_run
from hireloop.runlog import RunLog


def make_run(directory, agent, site_known, tokens, outcome="ready", job_id="1", end=True, purpose="understand", wrong=None):
    log = RunLog(directory)
    log.write("run_start", agent=agent, site_known=site_known,
              job={"site_type": "g", "company": "acme", "job_id": job_id})
    log.write("ai_call", purpose=purpose, input_tokens=tokens, cache_read_tokens=0, cache_write_tokens=0,
              output_tokens=0, tokens_known=tokens is not None,
              list_cost_usd=None if tokens is None else tokens / 1000)
    if end:
        log.end(outcome=outcome, wrong_answers=wrong)
    log.close()
    return log.path


def report(directory, capsys):
    assert cli.main(["report", str(directory)]) == 0
    return capsys.readouterr().out


def test_savings_and_failed_runs_are_shown(tmp_path, capsys):
    make_run(tmp_path, "learn", False, 1000)
    make_run(tmp_path, "learn", True, 100, job_id="2")
    make_run(tmp_path, "baseline", False, 2000, job_id="2")
    make_run(tmp_path, "baseline", False, 9000, job_id="3", outcome="failed")
    out = report(tmp_path, capsys)
    assert "against the first run: 90.0% of tokens (1 runs against 1)" in out
    assert "against the baseline, 1 jobs in both: 95.0%" in out
    assert "1/2 (50%)" in out and ": failed" in out
    assert "not checked" in out and "learn g/acme/2: 1 (1)" in out


def test_a_crashed_run_counts_as_a_failure_with_its_tokens(tmp_path, capsys):
    path = make_run(tmp_path, "learn", True, 70, end=False)
    with path.open("a") as file:
        file.write('{"event": "ai_')
    run = summarise_run(path)
    assert (run["outcome"], run["total_tokens"], run["tokens_known"]) == ("crashed", 70, False)
    out = report(tmp_path, capsys)
    assert "0/1 (0%)" in out and "at least 70" in out


def test_a_run_killed_mid_way_never_claims_a_complete_token_count(tmp_path):
    run = summarise_run(make_run(tmp_path, "learn", True, 70, end=False))
    assert (run["outcome"], run["total_tokens"], run["tokens_known"]) == ("crashed", 70, False)


@pytest.mark.parametrize(
    "first, repeat, expected",
    [
        ((1000, None), (100,), "at least 80.0% of tokens"),  # mean before is at least (1000 + 0) / 2
        ((1000,), (100, None), "at most 95.0% of tokens"),
        ((1000, None), (100, None), "unknown (token counts are missing on both sides)"),
    ],
)
def test_missing_token_counts_bound_the_saving(tmp_path, capsys, first, repeat, expected):
    for tokens in first:
        make_run(tmp_path, "learn", False, tokens)
    for tokens in repeat:
        make_run(tmp_path, "learn", True, tokens)
    assert f"against the first run: {expected}" in report(tmp_path, capsys)


def test_essay_tokens_are_shown_separately_and_counted_in_the_total(tmp_path, capsys):
    make_run(tmp_path, "learn", False, 300, purpose="essay")
    make_run(tmp_path, "learn", False, 100)
    header, row = report(tmp_path, capsys).splitlines()[:2]
    assert "essay tokens/run (in the total)" in header
    assert row.split()[:4] == ["learn", "2", "200", "150"]


def test_wrong_answers_travel_from_run_end_to_the_report(tmp_path, capsys):
    make_run(tmp_path, "learn", False, 10, wrong=2)
    make_run(tmp_path, "learn", False, 10)
    assert "2 (1 runs not checked)" in report(tmp_path, capsys)


def test_hand_trials_and_experiments_are_listed_and_never_averaged(tmp_path, capsys):
    make_run(tmp_path, "learn", False, 100)
    make_run(tmp_path, "hand", None, 9000)
    make_run(tmp_path, "hand", None, 9000)
    make_run(tmp_path, "experiment", None, 7000)
    out = report(tmp_path, capsys)
    assert "hand trials, not counted: 2" in out and "experiment runs, not counted: 1" in out
    assert out.splitlines()[1].split()[:3] == ["learn", "1", "100"]
    assert "9000" not in out and "7000" not in out


@pytest.mark.parametrize("content", ["", "garbage", '{"event": "run_start", "job": 5, "agent": "learn"}'])
def test_a_log_that_cannot_be_read_is_named(tmp_path, capsys, content):
    (tmp_path / "x.jsonl").write_text(content)
    assert "could not be read: x.jsonl" in report(tmp_path, capsys)


def test_no_logs_is_a_failure(tmp_path, capsys):
    assert cli.main(["report", str(tmp_path)]) == 1
    assert "no run logs" in capsys.readouterr().err
