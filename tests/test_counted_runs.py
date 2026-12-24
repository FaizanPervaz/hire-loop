"""The switch and the row for the counted runs, and the baseline given what the learning agent is given."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from experiments import pair_row
from hireloop import agent, baseline, cli, profile as profiles, store
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.types import Job

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("no_rules,asked,name", [(False, False, "learn"), (True, True, "learn-no-rules")])
def test_no_rules_sends_a_plain_question_to_the_ai(tmp_path, monkeypatch, no_rules, asked, name):
    sent = []

    def ask(**kw):
        sent.extend(q["label"] for q in json.loads(kw["prompt"])["questions"])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "email"}, "options": {}}
                            for q in json.loads(kw["prompt"])["questions"]]}
    monkeypatch.setattr(agent.ai, "ask", ask)
    form = '<form><label for="e">Email*</label><input id="e" required><button>Submit application</button></form>'
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=ROOT / "profiles" / "test.json", no_rules=no_rules)
    assert bool(sent) is asked
    lines = read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0]
    assert next(x for x in lines if x.get("event") == "run_start")["agent"] == name


def test_the_switch_is_a_flag_of_run_only():
    assert cli.build_parser().parse_args(["run", "u", "--no-rules"]).no_rules is True
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["app", "--no-rules"])


@pytest.mark.parametrize("lent,answers,agreed", [
    (True, {"why us": "Because.", "notice": "one month"}, ["i agree to the policy"]),
    (False, {"why us": "Kept."}, []),
])
def test_the_baseline_gets_what_the_learning_agent_would_use(lent, answers, agreed):
    me = profiles.load(ROOT / "profiles" / "test.json")
    me = replace(me, answer_book={"why us|h.test|acme": "Kept.", "why us|*run": "Because.", "notice|*run": "one month",
                                  "why us|h.test|other co": "Never."},
                 agreed={"i agree to the policy|*run": "2026-12-24", "i agree to theirs|h.test|other co": "2026-12-24"})
    one = baseline.Baseline(None, "u", me, ROOT / "profiles" / "test.json", None)
    one.lent = lent
    assert one.prepared(Job("u", "x", "acme", "1", "US", "Acme", answer_key="h.test|acme")) == (answers, agreed)


def log(folder: Path, name: str, url: str, *, agent_name="learn", outcome="ready", tokens=0, at="10:00:00",
        sha="abc", company="Acme", path="h1", steps=(), record=True, seen=(), ok=True) -> Path:
    stamp = f"2026-12-24T{at}+00:00"
    job = {"site_type": "greenhouse", "company": company.lower(), "company_name": company, "job_id": url[-1],
           "country": "US", "url": url}
    lines = [{"event": "run_start", "ts": stamp, "run_id": name, "agent": agent_name, "url": url, "job": job,
              "git_sha": sha, "profile_sha256": "sha256:p"} | (
                  {"given": {"cv_lines": 3}} if agent_name == "baseline" else {})]
    lines += [{"event": "step", "ts": stamp, "run_id": name, **step} for step in steps]
    if agent_name == "baseline":  # what it saw is in its prompt, what it filled in its steps
        view = {"number": 1, "fields": [{"label": label, "required": True, "control": "text", "value": value}
                                        for label, value in seen]}
        lines.insert(1, {"event": "ai_call", "ts": stamp, "purpose": "baseline_step", "ok": ok, "tokens_known": True,
                      "prompt": json.dumps({"page": view}), "input_tokens": tokens, "output_tokens": 0,
                      "cache_read_tokens": 0, "cache_write_tokens": 0, "list_cost_usd": 0.001})
    elif tokens:
        lines.append({"event": "ai_call", "ts": stamp, "purpose": "understand", "ok": ok, "tokens_known": tokens > 0,
                      "input_tokens": max(tokens, 0), "output_tokens": 0, "cache_read_tokens": 0,
                      "cache_write_tokens": 0, "list_cost_usd": 0.001})
    if outcome:
        lines.append({"event": "run_end", "ts": stamp, "outcome": outcome, "duration_ms": 2000, "path_hash": path,
                      "reason": None if outcome == "ready" else "no answer for required question: Why*",
                      "success": {"submit_reached": outcome != "failed"}})
    target = folder / "runs" / f"{name}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    if record:
        store.record(folder / "hireloop.db", target)
    return target


ONE, TWO = "https://boards.greenhouse.io/acme/jobs/1", "https://boards.greenhouse.io/acme/jobs/2"


def filled(label: str, value: str) -> list[dict]:
    detail = {"required": True, "occurrence": 0, "label": label}
    return [{"kind": "answer", "target": label.casefold(), "method": "profile", "ok": True, "page": 0, "detail": detail},
            {"kind": "fill", "target": label.casefold(), "method": "set_value", "ok": True, "page": 0,
             "detail": detail | {"actual": value, "control": "text"}}]


def pair(tmp_path: Path, **second) -> dict:
    folder, sheets = tmp_path / "app", tmp_path / "sheets"
    log(folder, "a1", ONE, tokens=960, at="10:00:00", steps=filled("Name", "Robin"))
    log(folder, "b", TWO, at="10:10:00", **({"steps": filled("Name", "Robin")} | second))
    extra = {name: log(folder, name, url, agent_name=agent_name, tokens=tokens, record=False, path=path, steps=steps,
                       seen=[("Name", "")])
             for name, url, agent_name, tokens, path, steps in (
                 ("r", TWO, "learn", 0, "h2", filled("Name", "Robin")),
                 ("c1", ONE, "baseline", 3000, None, filled("Name", "Robin")),
                 ("c2", TWO, "baseline", 4000, None, filled("Name", "Robin")))}
    sheets.mkdir()
    for n, url in ((1, ONE), (2, TWO)):
        (sheets / f"{n}.json").write_text(json.dumps({
            "url": url, "site_type": "greenhouse", "company": "acme", "job_id": str(n),
            "questions": [{"label": "Name", "required": True, "check": "equals", "expected": ["Robin"]}]}),
            encoding="utf-8")
    return {"folder": folder, "repeat": extra["r"], "baseline1": extra["c1"], "baseline2": extra["c2"],
            "sheet_dir": sheets}


def test_a_finished_pair_is_judged_by_the_sheet(tmp_path):
    found = pair_row.row(**pair(tmp_path))
    job1, job2 = found["sides"]["job1"], found["sides"]["job2"]
    assert (job1["tokens"]["sum"], job1["tokens"]["reading"], job1["ai_calls"], job1["seconds"]) == (960, 960, 1, 2)
    assert (job2["result"], job2["wrong"], job2["how"]["proven"]) == ("completed, 0 worked out", [], 1)
    assert (found["pair"], found["goal_95"], found["zero_calls"], found["zero_calls_nothing_empty"]) \
        == ("S1", "yes", "yes", "yes")
    assert found["saving"]["against_job1"]["without_cv"]["percent"] == 100.0 \
        == found["saving"]["against_baseline2"]["whole"]["percent"]
    assert found["sides"]["repeat"]["path_hash"] == "h2" and job2["path_hash"] == "h1"


def test_a_second_job_not_filled_to_the_end_has_no_saving(tmp_path):
    found = pair_row.row(**pair(tmp_path, outcome="failed"))
    assert found["sides"]["job2"]["result"] == "not to the end"
    assert found["saving"]["against_job1"]["whole"] == {"percent": None, "why_not": "job 2 was not filled to the end"}
    assert found["goal_95"] == "not counted"


def test_an_unknown_token_count_is_at_least_and_gives_no_saving(tmp_path):
    found = pair_row.row(**pair(tmp_path, tokens=-1))
    assert found["sides"]["job2"]["tokens"]["at_least"] and found["sides"]["job2"]["list_cost_usd"] is None
    assert found["saving"]["against_job1"]["without_cv"]["percent"] is None


def test_a_wrong_answer_is_named(tmp_path):
    found = pair_row.row(**pair(tmp_path, steps=filled("Name", "Somebody")))
    assert found["sides"]["job2"]["wrong"] == ["Name"]
    assert found["sides"]["job2"]["result"] == "not completed: wrong: Name"


@pytest.mark.parametrize("broken,why", [
    ({"outcome": None}, "without run_end"), ({"sha": "other"}, "not all of one version")])
def test_what_cannot_be_judged_is_refused(tmp_path, broken, why):
    with pytest.raises(pair_row.Refused, match=why):
        pair_row.row(**pair(tmp_path, **broken))


def test_a_missing_sheet_and_a_run_outside_the_record_are_refused(tmp_path):
    given = pair(tmp_path)
    (given["sheet_dir"] / "2.json").unlink()
    with pytest.raises(pair_row.Refused, match="no answer sheet"):
        pair_row.row(**given)
    log(given["folder"], "stray", TWO, record=False)
    with pytest.raises(pair_row.Refused, match="record does not hold"):
        pair_row.row(**given)


def test_a_job_applied_for_twice_is_refused(tmp_path):
    given = pair(tmp_path)
    log(given["folder"], "again", TWO, at="10:20:00")
    with pytest.raises(pair_row.Refused, match="applied for twice"):
        pair_row.row(**given)
