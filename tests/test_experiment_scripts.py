"""The scripts behind numbers in the report: the count, and no real page without being asked."""

import json

import pytest

from experiments import record_replay, second_job


def test_the_count_in_the_report():
    rows = second_job.count(json.loads(second_job.DATA.read_text(encoding="utf-8")))
    assert (sum(r["same"] for r in rows), sum(r["required"] for r in rows), len(rows)) == (146, 187, 20)


def test_only_the_same_wording_counts_and_optional_questions_do_not():
    first = {"questions": [{"label": "Why Acme?", "required": False}]}
    second = {"questions": [{"label": "Why Acme?*", "required": True}, {"label": "Your notice period?", "required": True},
                            {"label": "Pronouns", "required": False}]}
    row, = second_job.count([{"company": "acme", "company_name": "Acme", "first": first, "second": second}])
    assert (row["required"], row["same"], row["new"]) == (2, 1, ["Your notice period?"])


@pytest.mark.parametrize("step", ["record", "replay"])
def test_a_real_page_needs_the_word_live(step, tmp_path, monkeypatch):
    opened = []

    def open_page():
        opened.append(step)
        raise RuntimeError("a browser was started")

    monkeypatch.setattr(record_replay, "open_page", open_page)
    command = [step, "http://127.0.0.1:9/x", "--steps", str(tmp_path / "s.json"), "--runs", str(tmp_path)]
    with pytest.raises(SystemExit):
        record_replay.main(command)
    assert opened == []
    with pytest.raises(RuntimeError):
        record_replay.main([*command, "--live"])
    assert opened == [step]
