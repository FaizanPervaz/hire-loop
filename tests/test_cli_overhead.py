"""Tests for the CLI overhead experiment."""

import json

from experiments import cli_overhead
from hireloop import ai
from hireloop.runlog import read_run


def test_three_logged_calls_of_each_setup_even_when_one_fails(tmp_path, monkeypatch):
    seen = []

    def fake(system, prompt, timeout_s, lean):
        seen.append(lean)
        tokens = dict.fromkeys(("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens"),
                               1 if lean else 10)
        return ai._Result(None, tokens, 0.01, "not json" if len(seen) == 2 else '{"answer": "yes"}')

    monkeypatch.delenv("HIRELOOP_AI_ROUTE", raising=False)
    monkeypatch.setattr(ai, "_ask_cli", fake)
    path = cli_overhead.run(tmp_path / "runs", tmp_path / "out")
    result = json.loads(path.read_text(encoding="utf-8"))
    assert seen == [False, True] * 3
    assert [(i["setup"], i["ok"], i["total_tokens"]) for i in result["items"][:2]] == [
        ("default", True, 40), ("lean", False, 4)]
    assert len(result["items"]) == 6 and result["git_sha"] and result["input_sha256"].startswith("sha256:")
    lines, damaged = read_run(tmp_path / "runs" / f"{result['run_id']}.jsonl")
    assert not damaged and lines[0]["agent"] == "experiment"
    assert sum(x["event"] == "ai_call" for x in lines) == 6 and lines[-1]["event"] == "run_end"
