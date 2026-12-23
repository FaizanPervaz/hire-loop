"""experiments.score: a run is judged against the sheet a person wrote beforehand."""

import json

import pytest

from experiments.score import main, score_run, scoreboard
from hireloop import report
from hireloop.text import normalise


def question(label, check, expected=(), legal=False, required=True):
    return {"label": label, "context": None, "required": required, "legal": legal, "check": check,
            "expected": list(expected)}


SANCTION = "Are you a citizen of a sanctioned country?"
FOLLOW_UP = "If you selected a response above, which of these also applies?"
SHEET = {
    "schema": 1, "url": "https://boards.greenhouse.io/embed/job_app?for=acme&token=7", "site_type": "greenhouse",
    "company": "acme", "job_id": "7", "questions": [
        question("First Name", "equals", ["Jordan"]),
        question(SANCTION, "equals", ["None of the above"], legal=True),
        question(FOLLOW_UP, "equals", ["Not applicable"], legal=True),
    ],
}
JOB = {"site_type": "greenhouse", "company": "acme", "company_name": "Acme", "job_id": "7"}


def log(path, fills, *, seen=None, outcome="ready", reason=None, end=True, job=JOB, run="r1"):
    """A log as the agent writes it: an understand step per question seen, a fill step per field filled."""
    lines = [{"event": "run_start", "agent": "learn", "url": SHEET["url"], "job": job}]
    for label in (seen if seen is not None else [label for label, _ in fills]):
        lines.append({"event": "step", "kind": "understand", "target": normalise(label, "Acme")})
    for label, actual in fills:
        lines.append({"event": "step", "kind": "fill", "target": normalise(label, "Acme"),
                      "detail": {"actual": actual, "control": "checkbox" if actual is True else "text"}, "ok": True})
    if end:
        lines.append({"event": "run_end", "outcome": outcome, "reason": reason, "duration_ms": 1000,
                      "wrong_answers": None})
    path = path / f"{run}.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return path


def verdicts(path, questions=None):
    result = score_run(path, [SHEET if questions is None else {**SHEET, "questions": questions}])
    return {row["label"]: row["verdict"] for row in result["rows"]}, result


RIGHT = [("First Name", "Jordan"), (SANCTION, "None of the above"), (FOLLOW_UP, "Not applicable")]


def test_the_failure_005_answer_scores_wrong_and_legal(tmp_path):
    got, result = verdicts(log(tmp_path, RIGHT[:2] + [(FOLLOW_UP, "U.S. citizen")]))
    assert got[FOLLOW_UP] == "wrong"
    assert (result["counts"]["wrong"], result["legal"]["wrong"], result["counts"]["right"]) == (1, 1, 2)


def test_a_correct_run_scores_right(tmp_path):
    _, result = verdicts(log(tmp_path, RIGHT))
    assert (result["counts"]["right"], result["counts"]["wrong"], result["legal"]["right"]) == (3, 0, 2)


@pytest.mark.parametrize("check, expected, actual, verdict", [
    ("equals", ["Jordan"], "  jordan ", "right"),
    ("equals", ["Jordan"], "", "left_blank"),
    ("equals", ["+1 415 555 0132"], "(415) 555-0132", "right"),
    ("equals", ["+1 415 555 0132"], "(415) 555-9999", "wrong"),
    ("equals", ["+1 415 555 0132"], "0132", "wrong"),
    ("one_of", ["United States +1", "United States"], "+1", "right"),
    ("one_of", ["United Kingdom +44"], "+1", "wrong"),
    ("one_of", ["LinkedIn", "Job board"], "Job board", "right"),
    ("equals", ["LinkedIn"], ["LinkedIn"], "right"),
    ("equals", ["LinkedIn"], ["LinkedIn", "Indeed"], "wrong"),
    ("one_of", ["LinkedIn", "Indeed"], ["Indeed"], "right"),
    ("equals", ["Acknowledge/Confirm"], True, "right"),
    ("equals", ["No"], True, "wrong"),
    ("equals", ["Yes"], False, "left_blank"),
    ("file", ["resume.pdf"], "resume.pdf", "right"),
    ("file", ["resume.pdf"], ["resume.pdf"], "right"),
    ("file", ["resume.pdf"], "file name not shown", "left_blank"),
    ("file", ["resume.pdf"], "other.pdf", "wrong"),
    ("blank", [], "", "right"),
    ("blank", [], "anything", "wrong"),
    ("stop", [], "Yes", "wrong"),
    ("by_person", [], "An essay", "not_checked"),
    ("by_person", [], "", "left_blank"),
    ("no_such_check", [], "x", "not_checked"),
])
def test_one_field(tmp_path, check, expected, actual, verdict):
    got, _ = verdicts(log(tmp_path, [("Q", actual)]), [question("Q", check, expected)])
    assert got["Q"] == verdict


def test_stopping_on_the_stop_question_is_correct_and_the_rest_is_not_reached(tmp_path):
    sheet = [question("Salary?", "stop"), question("City", "equals", ["San Francisco"])]
    path = log(tmp_path, [], seen=["Salary?"], outcome="needs_person",
               reason="no answer for required logistics question: Salary?")
    got, result = verdicts(path, sheet)
    assert got == {"Salary?": "stopped_correctly", "City": "not_checked"}
    assert result["ended_early"]


def test_stopping_on_a_question_that_has_an_answer_is_left_blank(tmp_path):
    path = log(tmp_path, [], seen=["City"], outcome="needs_person", reason="no answer for required contact question: City")
    got, _ = verdicts(path, [question("City", "equals", ["San Francisco"])])
    assert got == {"City": "left_blank"}


def test_questions_missing_on_either_side_are_listed_not_counted_right(tmp_path):
    got, result = verdicts(log(tmp_path, RIGHT[:1] + [("Favourite colour?", "Blue")]))
    assert got[SANCTION] == "not_checked" and result["counts"]["right"] == 1
    assert result["not_on_sheet"] == [normalise("Favourite colour?", "Acme")]


def test_two_fields_with_one_label_are_both_checked(tmp_path):
    sheet = [question("Website", "equals", ["a"]), question("Website", "equals", ["a"])]
    got = score_run(log(tmp_path, [("Website", "a"), ("Website", "b")]), [{**SHEET, "questions": sheet}])
    assert sorted(row["verdict"] for row in got["rows"]) == ["right", "wrong"]


def test_a_company_name_in_the_label_still_matches(tmp_path):
    got, _ = verdicts(log(tmp_path, [("Why Acme?", "")], seen=["Why Acme?"]), [question("Why Acme?", "blank")])
    assert got == {"Why Acme?": "right"}


def test_a_run_with_no_sheet_or_no_end_is_never_scored_clean(tmp_path):
    other = log(tmp_path, RIGHT, job={**JOB, "company": "other", "job_id": "9"}, run="r2")
    other.write_text(other.read_text().replace("token=7", "token=9"), encoding="utf-8")
    assert score_run(other, [SHEET])["counts"] is None
    crashed = score_run(log(tmp_path, RIGHT[:1], end=False, run="r3"), [SHEET])
    assert crashed["ended_early"] and crashed["counts"]["right"] == 1


def test_the_command_writes_one_result_leaves_the_log_alone_and_the_report_reads_it(tmp_path, capsys):
    runs, sheets, out = tmp_path / "runs", tmp_path / "sheets", tmp_path / "evidence" / "experiments"
    runs.mkdir(), sheets.mkdir()
    path = log(runs, RIGHT[:2] + [(FOLLOW_UP, "U.S. citizen")])
    before = path.read_bytes()
    (sheets / "greenhouse-acme-7.json").write_text(json.dumps(SHEET), encoding="utf-8")
    main([str(runs), "--expected", str(sheets), "--out", str(out)])
    assert path.read_bytes() == before and len(list(out.glob("score-*.json"))) == 1
    capsys.readouterr()
    assert report.command(type("A", (), {"runs": str(runs)})) == 0
    printed = capsys.readouterr().out
    assert "not checked" not in printed.splitlines()[1] and " 1  " in printed.splitlines()[1]


@pytest.mark.parametrize("make", [lambda p: None, lambda p: p.mkdir()])
def test_no_sheets_is_refused(tmp_path, make):
    make(tmp_path / "sheets")
    log(tmp_path, RIGHT)
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--expected", str(tmp_path / "sheets"), "--out", str(tmp_path / "out")])


def test_no_runs_is_refused(tmp_path):
    (tmp_path / "s.json").write_text(json.dumps(SHEET), encoding="utf-8")
    (tmp_path / "runs").mkdir()
    with pytest.raises(SystemExit):
        main([str(tmp_path / "runs"), "--expected", str(tmp_path), "--out", str(tmp_path / "out")])


def test_a_stop_question_is_not_a_correct_stop_when_the_run_stopped_elsewhere(tmp_path):
    sheet = [question("Salary?", "stop"), question("City", "equals", ["San Francisco"])]
    path = log(tmp_path, [], seen=["Salary?", "City"], outcome="needs_person",
               reason="no answer for required contact question: City")
    got, _ = verdicts(path, sheet)
    assert got["Salary?"] == "left_blank"


def steps(path, *details, run="r9"):
    """A log with one fill step per (label, detail), details written as given."""
    lines = [{"event": "run_start", "agent": "baseline", "url": SHEET["url"], "job": JOB}]
    lines += [{"event": "step", "kind": "fill", "target": label, "detail": detail} for label, detail in details]
    lines.append({"event": "run_end", "outcome": "ready", "reason": None, "wrong_answers": None})
    path = path / f"{run}.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return path


@pytest.mark.parametrize("detail", [{}, {"actual": None, "error": "TimeoutError"}])
@pytest.mark.parametrize("check, expected", [("blank", []), ("equals", ["x"]), ("stop", [])])
def test_a_fill_with_no_readback_is_not_checked(tmp_path, detail, check, expected):
    got, _ = verdicts(steps(tmp_path, ("Q", detail)), [question("Q", check, expected)])
    assert got["Q"] == "not_checked"


@pytest.mark.parametrize("control, verdict", [("checkbox", "right"), ("checkbox_group", "not_checked"),
                                             (None, "not_checked")])
def test_a_bare_tick_counts_only_for_a_lone_box(tmp_path, control, verdict):
    got, _ = verdicts(steps(tmp_path, ("Q", {"control": control, "actual": True})),
                      [question("Q", "equals", ["None of the above"], legal=True)])
    assert got["Q"] == verdict


def test_a_stop_is_credited_to_that_question_only(tmp_path):
    sheet = [question("Country of citizenship", "stop")]
    path = log(tmp_path, [], seen=["Country of citizenship"], outcome="needs_person",
               reason="no answer for required contact question: Country")
    got, _ = verdicts(path, sheet)
    assert got["Country of citizenship"] == "left_blank"
    long = "Tell us " + "very " * 80 + "much"
    cut = f"no answer for required unknown question: {long}"[:300]
    got, _ = verdicts(log(tmp_path, [], seen=[long], outcome="needs_person", reason=cut, run="r4"),
                      [question(long, "stop")])
    assert got[long] == "stopped_correctly"


def test_repeated_labels_with_a_value_missing_are_not_guessed(tmp_path):
    sheet = [question("Country", "equals", ["+1"]), question("Country", "equals", ["United States"])]
    result = score_run(log(tmp_path, [("Country", "United States")]), [{**SHEET, "questions": sheet}])
    assert [row["verdict"] for row in result["rows"]] == ["not_checked", "not_checked"]


def test_the_report_says_not_checked_when_nothing_was_judged(tmp_path, capsys):
    out = tmp_path / "evidence" / "experiments"
    log(tmp_path, [("Unrelated label", "x")])
    (tmp_path / "s.json").write_text(json.dumps(SHEET), encoding="utf-8")
    (tmp_path / "sheets").mkdir()
    (tmp_path / "s.json").rename(tmp_path / "sheets" / "s.json")
    main([str(tmp_path), "--expected", str(tmp_path / "sheets"), "--out", str(out)])
    assert "1 not on the sheet" in capsys.readouterr().out
    assert report.scored(out) == {}


def test_a_logged_key_that_names_the_company_still_matches(tmp_path):
    got, result = verdicts(log(tmp_path, [("Acme Profile URL", "x")]), [question("Acme Profile URL", "blank")])
    assert got["Acme Profile URL"] == "wrong" and result["not_on_sheet"] == []


def test_the_scoreboard_counts_runs_not_fields(tmp_path):
    free = score_run(log(tmp_path, RIGHT, run="a"), [SHEET])
    paid = score_run(log(tmp_path, RIGHT[:2] + [(FOLLOW_UP, "U.S. citizen")], run="b"), [SHEET])
    helped = log(tmp_path, RIGHT, run="c", outcome="needs_person")
    lines = helped.read_text().splitlines()
    call = {"event": "ai_call", "input_tokens": 100, "cache_read_tokens": 0, "cache_write_tokens": 0,
            "output_tokens": 20, "tokens_known": True, "list_cost_usd": 0.01}
    helped.write_text("\n".join(lines[:1] + [json.dumps(call)] + lines[1:]) + "\n", encoding="utf-8")
    unscored = score_run(log(tmp_path, [("Other", "x")], run="d"), [SHEET])
    board = scoreboard([free, paid, score_run(helped, [SHEET]), unscored, {**free, "agent": "hand"}])
    assert board == {"learn": {"runs": 4, "zero_call": 3, "completed_alone": 3, "mean_tokens": 30,
                               "tokens_known": True, "scored_runs": 3, "wrong": 1, "legal_wrong": 1}}


def test_a_run_a_person_helped_did_not_complete_alone(tmp_path):
    path = log(tmp_path, RIGHT)
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:1] + ['{"event": "human_help"}'] + lines[1:]) + "\n", encoding="utf-8")
    board = scoreboard([score_run(path, [SHEET])])
    assert board["learn"]["completed_alone"] == 0
