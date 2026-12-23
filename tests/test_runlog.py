"""Tests for the raw run log."""

import io
import json

import pytest

from hireloop.runlog import RunLog, path_hash, read_run, totals


def call(tokens=10, cost=0.5, known=True):
    values = dict.fromkeys(("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens"),
                           tokens if known else None)
    return {"event": "ai_call", **values, "tokens_known": known, "list_cost_usd": cost if known else None}


def test_lines_are_flushed_as_they_happen_with_gapless_seq(tmp_path):
    log = RunLog(tmp_path, site="greenhouse", company="Acme Inc.")
    log.write("run_start", agent="learn")
    log.write("step", kind="open")
    on_disk = [json.loads(x) for x in log.path.read_text(encoding="utf-8").splitlines()]
    assert [line["seq"] for line in on_disk] == [0, 1]
    assert all(line["run_id"] == log.run_id for line in on_disk)
    assert "-greenhouse-acme-inc-" in log.run_id
    log.close()


def test_an_existing_log_is_never_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr("hireloop.runlog.secrets.token_hex", lambda n: "0000")
    first = RunLog(tmp_path)
    first.write("run_start")
    first.close()
    monkeypatch.setattr("hireloop.runlog.datetime", _Frozen(first.run_id))
    with pytest.raises(FileExistsError):
        RunLog(tmp_path)


class _Frozen:
    def __init__(self, run_id):
        from datetime import datetime, timezone

        self._now = datetime.strptime(run_id.split("-")[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)

    def now(self, tz=None):
        return self._now


@pytest.mark.parametrize("event, fields", [("nope", {}), ("step", {"seq": 9}), ("step", {"ts": "x"})])
def test_unknown_events_and_reserved_fields_are_refused(tmp_path, event, fields):
    log = RunLog(tmp_path)
    with pytest.raises(ValueError):
        log.write(event, **fields)
    assert log.path.read_text() == ""
    log.close()


def test_run_end_totals_count_all_four_token_types(tmp_path):
    log = RunLog(tmp_path)
    for _ in range(2):
        fields = call()
        log.write(fields.pop("event"), **fields)
    log.write("human_help")
    end = log.end(outcome="ready")
    assert (end["ai_calls"], end["total_tokens"], end["list_cost_usd"], end["human_help"]) == (2, 80, 1.0, 1)
    assert end["tokens_known"] is True
    assert end["path_hash"] == path_hash([])


def test_unknown_tokens_make_totals_at_least():
    total = totals([call(), call(known=False)])
    assert (total["total_tokens"], total["tokens_known"], total["list_cost_usd"]) == (40, False, 0.5)


def test_an_unpriced_call_makes_the_cost_unknown_not_zero():
    assert totals([call(), call(cost=None)])["list_cost_usd"] is None


def test_path_hash_is_pinned_and_ignores_times_tokens_and_answers():
    step = {"event": "step", "kind": "fill", "page": 0, "target": "first name", "method": "set_value", "level": None}
    expected = "sha256:" + __import__("hashlib").sha256(b'[["fill",0,"first name","set_value",null]]').hexdigest()
    assert path_hash([step]) == expected
    assert path_hash([{**step, "ms": 9, "detail": {"actual": "x"}, "ts": "t"}, call()]) == expected
    assert path_hash([{**step, "method": "other"}]) != expected


def test_read_run_keeps_good_lines_and_reports_a_truncated_one(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_bytes(b'{"event":"run_start"}\n{"event":"ai_ca')
    assert read_run(path) == ([{"event": "run_start"}], True)
    path.write_bytes(b'{"event":"run_start"}\n')
    assert read_run(path) == ([{"event": "run_start"}], False)


def test_the_counter_shows_tokens_cost_calls_and_seconds(tmp_path):
    screen = io.StringIO()
    log = RunLog(tmp_path, counter=screen)
    fields = call()
    log.write(fields.pop("event"), **fields)
    assert "tokens 40 | list-price equivalent $0.5000 | AI calls 1 | " in screen.getvalue()
    log.end(outcome="ready")
    assert screen.getvalue().endswith("\n")


def test_text_that_cannot_be_encoded_still_gets_its_line(tmp_path):
    log = RunLog(tmp_path)
    log.write("error", text="bad \ud800 char")
    log.close()
    assert read_run(log.path)[0][0]["text"] == "bad \ud800 char"
