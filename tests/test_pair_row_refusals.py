"""What a row must not claim: arch's reading of experiments/pair_row.py. Invented logs only."""

import json

import pytest

from experiments import pair_row
from tests.test_counted_runs import ONE, log, pair


def rewrite(path, change):
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    for line in lines:
        change(line)
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")


def every_log(given):
    return [*(given["folder"] / "runs").glob("*.jsonl")]


def test_two_companies_without_a_stated_name_are_never_called_the_same(tmp_path):
    """Greenhouse states no company: both names are empty, the addresses say acme and other."""
    given = pair(tmp_path)

    def nameless(line):
        if line["event"] == "run_start":
            line["job"]["company_name"] = ""
            if line["job"]["job_id"] == "2":
                line["job"]["company"] = "other"
    for path in every_log(given):
        rewrite(path, nameless)
    assert pair_row.row(**given)["pair"] != "S1"


@pytest.mark.parametrize("reason", ["several pages: tested up to page 1",
                                    "this portal sends each page as you go: tested up to page 1",
                                    "Next not pressed on page 1: no further page is announced"])
def test_a_form_of_several_pages_is_named_as_that(tmp_path, reason):
    given = pair(tmp_path, outcome="failed")
    rewrite(given["folder"] / "runs" / "b.jsonl",
            lambda line: line.update(reason=reason) if line["event"] == "run_end" else None)
    assert pair_row.row(**given)["sides"]["job2"]["result"] == "page 1 of several"


def test_a_repeat_of_another_job_is_refused(tmp_path):
    given = pair(tmp_path)
    given["repeat"] = log(given["folder"], "r-other", ONE, record=False)
    (given["folder"] / "runs" / "r.jsonl").unlink()
    with pytest.raises(pair_row.Refused):
        pair_row.row(**given)


@pytest.mark.parametrize("side,agent", [("b", "baseline"), ("b", "learn-no-rules"), ("c2", "learn")])
def test_a_run_of_the_wrong_agent_is_refused(tmp_path, side, agent):
    given = pair(tmp_path)
    rewrite(given["folder"] / "runs" / f"{side}.jsonl",
            lambda line: line.update(agent=agent) if line["event"] == "run_start" else None)
    with pytest.raises(pair_row.Refused):
        pair_row.row(**given)


def test_runs_whose_version_nobody_knows_are_refused(tmp_path):
    given = pair(tmp_path)
    for path in every_log(given):
        rewrite(path, lambda line: line.update(git_sha="unknown") if line["event"] == "run_start" else None)
    with pytest.raises(pair_row.Refused):
        pair_row.row(**given)


def test_a_sound_pair_still_gives_a_row(tmp_path):
    found = pair_row.row(**pair(tmp_path))
    assert found["pair"] == "S1" and found["sides"]["job2"]["result"] == "completed, 0 worked out"


def test_without_stated_names_the_sealed_list_alone_decides(tmp_path):
    """Two companies under /jobs/: the address names neither."""
    given = pair(tmp_path)

    def nameless(line):
        if line["event"] == "run_start":
            line["job"] |= {"company_name": "", "company": "jobs"}
    for path in every_log(given):
        rewrite(path, nameless)
    assert pair_row.row(**given)["pair"] is None
    assert pair_row.row(**given, kind="S2")["pair"] == "S2"
