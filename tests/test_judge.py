"""The one judge of the counted runs (experiments.md 3): arch's five mutations, and each check fed nothing.

Invented questions and logs only.
"""

import json
import os
import subprocess
import sys

import pytest

from experiments import judge, pair_row, score
from tests.test_counted_runs import ONE, ROOT, TWO, filled, log, pair

SHEET = {"url": ONE, "site_type": "greenhouse", "company": "acme", "job_id": "1"}


def asks(label, check, expected=(), required=True, **more):
    return {"label": label, "check": check, "expected": list(expected), "required": required} | more


def ours(label, actual, control="text", required=True):
    detail = {"required": required, "occurrence": 0, "label": label}
    return [{"event": "step", "kind": "fill", "target": label.casefold(), "method": "set_value", "ok": True,
             "detail": detail | {"actual": actual, "control": control}}]


def left(label, why="not in your profile"):
    return [{"event": "step", "kind": "answer", "target": label.casefold(), "method": "skip", "ok": False,
             "detail": {"required": True, "occurrence": 0, "label": label, "why": why}}]


def theirs(label, actual, control="text", seen=""):
    """The baseline: what it saw in its prompt, then its fill, which carries no label."""
    view = {"number": 1, "fields": [{"label": label, "control": control, "required": True, "value": seen}]}
    lines = [{"event": "ai_call", "purpose": "baseline_step", "prompt": json.dumps({"page": view})}]
    if actual is not None:
        lines.append({"event": "step", "kind": "fill", "target": label.casefold(), "method": "set_value", "ok": True,
                      "detail": {"actual": actual, "control": control}})
    return lines


def verdict(question, lines, baseline=False):
    boxes = judge.baseline_boxes(lines, "Acme") if baseline else judge.agent_boxes(lines, {})
    return judge.job(dict(SHEET, questions=[question]), boxes, "Acme", True)["rows"][0]["verdict"]


@pytest.mark.parametrize("question,actual,control,expected", [
    (asks("River", "equals", ["Indus"]), "Indus", "text", "right"),
    (asks("River", "equals", ["Indus"]), "Nile", "text", "wrong"),
    (asks("River", "equals", ["+92 321 000"]), "321000", "text", "testers"),  # the same digits, not as written
    (asks("River", "equals", ["+92"]), "+1", "select", "wrong"),
    (asks("Lighthouse", "blank"), "Old one", "text", "wrong"),
    (asks("Consent", "empty_or_declining"), "Prefer not to say", "select", "right"),
    (asks("Consent", "empty_or_declining"), "prefer not to say", "text", "wrong"),  # typed words decline nothing
    (asks("Consent", "empty_or_declining"), True, "checkbox", "testers"),
    (asks("Boat", "open", ["No"]), "No", "radio", "open_true"),
    (asks("Boat", "open", ["No"]), "Yes", "radio", "wrong"),
    (asks("Garden", "written"), "Roses.", "textarea", "testers"),
    (asks("Map", "file", ["cv.pdf"]), "file name not shown", "file", "testers"),
])
def test_the_same_box_gets_the_same_verdict_from_both_agents(question, actual, control, expected):
    """Mutation 1: the baseline scored milder, or harsher, than ours."""
    assert verdict(question, ours(question["label"], actual, control)) == expected
    assert verdict(question, theirs(question["label"], actual, control), baseline=True) == expected


@pytest.mark.parametrize("question,expected", [
    (asks("River", "equals", ["Indus"]), "empty"), (asks("Lighthouse", "blank"), "right"),
    (asks("Consent", "empty_or_declining"), "right"), (asks("Boat", "open", ["No"]), "empty"),
    (asks("Garden", "written"), "empty"), (asks("Bicycle", "one_of", ["Red"], empty_is_right=True), "right"),
])
def test_a_box_both_saw_and_left_is_judged_alike(question, expected):
    assert verdict(question, left(question["label"])) == expected
    assert verdict(question, theirs(question["label"], None), baseline=True) == expected


def test_a_box_never_seen_is_not_reached_and_never_right():
    for question in (asks("Lighthouse", "blank"), asks("River", "equals", ["Indus"])):
        assert verdict(question, []) == "not_reached"


@pytest.mark.parametrize("by,blank,other", [("site", "wrong", "testers"), ("unsure", "wrong", "testers"),
                                            ("unread", "testers", "testers"), ("gone", "right", "empty")])
def test_a_value_that_is_not_in_the_log_never_passes_as_empty(by, blank, other):
    lines = [{"event": "step", "kind": "holds", "target": "river", "method": "rule", "ok": True,
              "detail": {"by": by, "label": "River", "occurrence": 0, "required": True}}]
    assert verdict(asks("River", "blank"), lines) == blank
    assert verdict(asks("River", "equals", ["Indus"]), lines) == other


def test_a_value_lost_at_the_end_is_not_judged_by_what_was_once_there():
    lost = {"event": "step", "kind": "fill", "target": "river", "method": "recheck", "ok": False,
            "detail": {"label": "River", "occurrence": 0, "required": True}}
    assert verdict(asks("River", "equals", ["Indus"]), ours("River", "Indus") + [lost]) == "testers"


def drafted(tmp_path, text, in_the_call=True):
    step = {"kind": "fill", "target": "boat", "method": "draft", "ok": True,
            "detail": {"draft": True, "required": True, "occurrence": 0, "label": "Boat"}}
    path = log(tmp_path / "app", "x", ONE, record=False, steps=[step])
    lines = path.read_text(encoding="utf-8").splitlines()
    call = {"event": "ai_call", "purpose": "essay", "ok": True, "tokens_known": True, "input_tokens": 5,
            "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "list_cost_usd": 0.0,
            "prompt": json.dumps({"questions": [{"q": 0, "question": "Boat" if in_the_call else "Other"}]})}
    path.write_text("\n".join([lines[0], json.dumps(call), *lines[1:]]) + "\n", encoding="utf-8")
    if text is not None:
        (path.with_suffix("")).mkdir()
        (path.with_suffix("") / "drafts.json").write_text(json.dumps({"boat|0": {"text": text, "options": ["Yes"]}}),
                                                          encoding="utf-8")
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    (sheets / "1.json").write_text(json.dumps(dict(SHEET, questions=[asks("Boat", "open", ["No"])])),
                                   encoding="utf-8")
    return path, sheets


def test_a_wrong_worked_out_choice_is_called_wrong(tmp_path):
    """Mutation 3: its value is in no log, only beside it."""
    found = pair_row.one_job(*drafted(tmp_path, "Yes"))
    assert found["result"] == "not completed: wrong: Boat"
    assert found["how"]["worked out"] == 1 and found["how"]["worked out used again"] == 0


def test_a_true_worked_out_choice_stands_apart_and_one_used_again_is_said(tmp_path):
    found = pair_row.one_job(*drafted(tmp_path, "No", in_the_call=False))
    assert found["result"] == "completed, 1 worked out" and found["rows"][0]["verdict"] == "open_true"
    assert found["how"]["worked out used again"] == 1
    assert any(name.endswith("drafts.json") for name in found["sha256"]["logs"])


def test_a_worked_out_box_without_its_text_stops_the_script(tmp_path):
    with pytest.raises(judge.Refused, match="drafts.json"):
        pair_row.one_job(*drafted(tmp_path, None))


def test_a_value_in_a_box_that_must_stay_empty_fails_the_job(tmp_path):
    """Mutation 4."""
    given = pair(tmp_path, steps=filled("Name", "Robin") + filled("Lighthouse", "Old one"))
    sheet = json.loads((given["sheet_dir"] / "2.json").read_text(encoding="utf-8"))
    sheet["questions"].append(asks("Lighthouse", "blank", required=False))
    (given["sheet_dir"] / "2.json").write_text(json.dumps(sheet), encoding="utf-8")
    assert pair_row.row(**given)["sides"]["job2"]["result"] == "not completed: wrong: Lighthouse"


@pytest.mark.parametrize("purpose,part", [("understand", "reading"), ("layout", "reading"), ("essay", "work_out"),
                                          ("essay_check", "check"), ("cv", "cv"), ("repair", "repair"),
                                          ("baseline_step", "baseline")])
def test_every_purpose_is_in_the_sum_and_in_one_part(purpose, part):
    """Mutation 2: a purpose missing in the sum."""
    call = {"purpose": purpose, "tokens_known": True, "input_tokens": 1, "output_tokens": 2,
            "cache_read_tokens": 3, "cache_write_tokens": 4}
    used = pair_row.tokens([call])
    assert used["sum"] == used[part] == 10 == sum(used[name] for name in pair_row.PARTS)


@pytest.mark.parametrize("purpose", [None, "", "custom", "zorp"])
def test_a_purpose_nobody_named_stops_the_script(purpose):
    with pytest.raises(judge.Refused):
        pair_row.tokens([{"purpose": purpose}])


def add(path, **call):
    lines = path.read_text(encoding="utf-8").splitlines()
    base = {"event": "ai_call", "purpose": "understand", "tokens_known": True, "input_tokens": 0, "output_tokens": 0,
            "cache_read_tokens": 0, "cache_write_tokens": 0, "list_cost_usd": 0.0}
    lines.insert(-1, json.dumps(base | call))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.mark.parametrize("call", [{"ok": False}, {}])
def test_a_pair_with_a_failed_call_shows_no_saving(tmp_path, call):
    """Mutation 5. A call that does not say it was answered counts as not answered."""
    given = pair(tmp_path)
    add(given["folder"] / "runs" / "b.jsonl", **call)
    found = pair_row.row(**given)
    assert found["sides"]["job2"]["ai_lost"] == ["understand"] and found["goal_95"] == "not counted"
    assert all(way["percent"] is None for way in found["saving"]["against_job1"].values())


def test_a_failed_call_a_later_one_answered_is_no_loss(tmp_path):
    given = pair(tmp_path)
    add(given["folder"] / "runs" / "b.jsonl", ok=False)
    add(given["folder"] / "runs" / "b.jsonl", ok=True)
    found = pair_row.row(**given)
    assert not found["sides"]["job2"]["ai_lost"] and found["sides"]["job2"]["calls_failed"] == 1


def test_the_cv_read_on_upload_is_in_the_first_job_and_the_main_saving_leaves_it_out(tmp_path):
    given = pair(tmp_path)
    upload = given["folder"] / "cv-runs" / "u.jsonl"
    upload.parent.mkdir()
    upload.write_text(json.dumps({"event": "ai_call", "purpose": "cv", "ok": True, "tokens_known": True,
                                  "input_tokens": 500, "output_tokens": 0, "cache_read_tokens": 0,
                                  "cache_write_tokens": 0, "list_cost_usd": 0.0}) + "\n", encoding="utf-8")
    add(given["folder"] / "runs" / "b.jsonl", ok=True, input_tokens=96)
    found = pair_row.row(**given)
    assert found["sides"]["job1"]["tokens"]["sum"] == 1460 and found["sides"]["job1"]["tokens"]["cv"] == 500
    ways = found["saving"]["against_job1"]
    assert (ways["without_cv"]["percent"], ways["whole"]["percent"], ways["reading"]["percent"]) == (90.0, 93.4, 90.0)
    assert found["saving"]["against_baseline2"]["reading"]["percent"] is None and found["goal_95"] == "no"


@pytest.mark.parametrize("given_", [None, {}, {"cv_lines": 0}])
def test_a_baseline_without_the_cv_is_not_used(tmp_path, given_):
    given = pair(tmp_path)
    path = given["baseline2"]
    path.write_text(path.read_text(encoding="utf-8").replace('"given": {"cv_lines": 3}', f'"given": {json.dumps(given_)}'),
                    encoding="utf-8")
    with pytest.raises(judge.Refused, match="CV"):
        pair_row.row(**given)


def test_a_required_box_the_sheet_does_not_have_keeps_the_job_from_completed(tmp_path):
    found = pair_row.row(**pair(tmp_path, steps=filled("Name", "Robin") + filled("Zorp", "x")))
    job2 = found["sides"]["job2"]
    assert job2["result"] == "filled to the end, 1 to be judged"
    assert [r["label"] for r in job2["not_on_sheet"]] == ["Zorp"]


def test_two_testers_who_agree_decide_and_two_who_differ_do_not():
    question = dict(SHEET, questions=[asks("Garden", "written")])
    boxes = judge.agent_boxes(ours("Garden", "Roses.", "textarea"), {})
    for said, result in ((["right", "right"], "completed, 0 worked out"),
                         (["wrong", "wrong"], "not completed: wrong: Garden"),
                         (["right", "wrong"], "filled to the end, 1 to be judged"),
                         (["right"], "filled to the end, 1 to be judged"), ([], "filled to the end, 1 to be judged")):
        assert judge.job(question, boxes, "Acme", True, {"garden|0": said})["result"] == result


@pytest.mark.parametrize("check", [None, "", "stop", "by_person"])
def test_a_check_this_script_does_not_know_stops_it(check):
    with pytest.raises(judge.Refused):
        judge.judge({"label": "x", "check": check}, None)


@pytest.mark.parametrize("end", [
    None, {}, {"success": {}}, {"success": {"submit_reached": False}, "outcome": "ready"},
    {"success": {"submit_reached": True}, "outcome": "failed", "reason": "TypeError: zorp"},
    {"success": {"submit_reached": True}, "outcome": "failed", "reason": "step cap reached"},
    {"success": {"submit_reached": True}, "outcome": "needs_person", "reason": "captcha"},
])
def test_what_did_not_reach_the_end_is_not_filled_to_the_end(end):
    assert judge.to_the_end([] if end is None else [{"event": "run_end"} | end]) is False


@pytest.mark.parametrize("word", ["open", "written", "empty_or_declining"])
def test_the_old_scorer_refuses_the_new_sheets(tmp_path, word):
    log(tmp_path, "x", TWO, record=False)
    (tmp_path / "1.json").write_text(json.dumps(dict(SHEET, questions=[asks("x", word)])), encoding="utf-8")
    with pytest.raises(SystemExit, match="pair_row"):
        score.main([str(tmp_path / "runs"), "--expected", str(tmp_path), "--out", str(tmp_path / "out")])


@pytest.mark.parametrize("cv,first,second,theirs,start", [
    (0, 100, 0, 3000, 1),
    (1000, 5000, 0, 3000, 2),   # level after two counts
    (1000, 5001, 0, 3000, 3),
    (1620, 4748, 800, 3258, 3),
    (0, 3000, 3000, 3000, "never"),
    (0, 10, 3500, 3000, "never"),  # a cheap first does not help where the second is dearer
])
def test_from_which_application_on_we_are_cheaper(cv, first, second, theirs, start):
    assert pair_row.cheaper_from(cv, first, second, theirs, theirs) == start
    if start != "never":
        behind = [n for n in range(1, 40) if cv + first + (n - 1) * second > n * theirs]
        assert start == (behind[-1] + 1 if behind else 1)


def test_the_row_carries_both_running_sums_with_the_cv_once_and_the_first_job_assumed(tmp_path):
    given = pair(tmp_path)
    given.pop("baseline1").unlink()
    readings(given, 8000, 0)
    found = pair_row.row(**given)
    even = found["break_even"]
    assert even["first_comparison"] == "assumed"
    assert (even["tokens"]["ours"], even["tokens"]["theirs"]) == ([8960, 8960], [4000, 8000])
    assert (even["tokens"]["from"], even["tokens"]["basis"], even["tokens"]["first_dearer"]) == (3, "calculated", True)
    assert "cheaper from application 3 on" in pair_row.line(found)
    all_ = pair_row.overall([found])
    assert all_["all"]["running_sums_ours_theirs"] == [[8960, 4000], [8960, 8000]]
    assert all_["all"]["cheaper_from"] == "not within the 2 applications run" and all_["all"]["from"] == {"3": 1}
    assert all_["greenhouse"] == all_["all"]


def cv_log(path, *purposes, tokens=0, ok=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({
        "event": "ai_call", "purpose": purpose, "ok": ok, "tokens_known": True, "input_tokens": tokens,
        "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "list_cost_usd": 0.0}) + "\n"
        for purpose in purposes), encoding="utf-8")
    return path


def test_a_cv_read_in_no_log_gives_no_break_even_until_its_log_is_named(tmp_path):
    given = pair(tmp_path)
    with pytest.raises(judge.Refused, match="no CV log"):
        pair_row.row(**given, cv_log=[tmp_path / "nowhere"])
    assert "--cv-log" in pair_row.row(**given)["break_even"]["why_not"]
    whole = cv_log(tmp_path / "list" / "cv-runs" / "z.jsonl", "cv", "cv_lines", "cv_check", tokens=100)
    # Once, however often it is named, as a file or as its folder.
    found = pair_row.row(**given, cv_log=[whole, whole.parent])
    assert found["break_even"]["tokens"]["cv"] == 300 and found["sides"]["job1"]["tokens"]["cv"] == 300


@pytest.mark.parametrize("broken", [{"outcome": "failed"}, {"tokens": -1}])
def test_a_pair_that_cannot_be_counted_has_no_break_even_and_is_listed(tmp_path, broken):
    found = pair_row.row(**pair(tmp_path, **broken))
    assert found["break_even"]["why_not"]
    assert pair_row.overall([found])["all"]["not_counted"] == [found["break_even"]["why_not"]]
    assert pair_row.overall([found])["all"]["cheaper_from"] is None


def test_the_printed_rows_are_read_back(tmp_path, capsys):
    given = pair(tmp_path)
    readings(given, 0, 0)
    assert pair_row.main([str(given["folder"]), "--sheets", str(given["sheet_dir"]),
                          "--baseline2", str(given["baseline2"]), "--repeat", str(given["repeat"]),
                          "--baseline1", str(given["baseline1"])]) == 0
    saved = tmp_path / "row1.txt"
    saved.write_text(capsys.readouterr().out, encoding="utf-8")
    assert pair_row.main(["--all", str(saved)]) == 0
    assert json.loads(capsys.readouterr().out)["all"]["applications"] == 2


@pytest.mark.parametrize("baseline", [False, True])
def test_one_required_box_left_empty_is_never_completed(baseline):
    """R1: with the empty boxes forgotten, this job would read "completed"."""
    questions = [asks("River", "equals", ["Indus"]), asks("Town", "equals", ["Lahore"])]
    lines = theirs("River", "Indus") if baseline else ours("River", "Indus") + left("Town")
    if baseline:  # it saw both boxes and filled one
        view = json.loads(lines[0]["prompt"])
        view["page"]["fields"].append({"label": "Town", "control": "text", "required": True, "value": ""})
        lines[0]["prompt"] = json.dumps(view)
    boxes = judge.baseline_boxes(lines, "Acme") if baseline else judge.agent_boxes(lines, {})
    found = judge.job(dict(SHEET, questions=questions), boxes, "Acme", True)
    assert found["result"] == "filled to the end, 1 empty"
    assert found["empty"] == [{"label": "Town", "why": "no reason given" if baseline else "not in your profile"}]


def test_no_call_and_an_empty_box_is_not_a_success_of_learning(tmp_path):
    steps = filled("Name", "Robin") + [{"kind": "answer", "target": "town", "method": "skip", "ok": False, "page": 0,
                                        "detail": {"required": True, "occurrence": 0, "label": "Town",
                                                   "why": "not in your profile"}}]
    given = pair(tmp_path, steps=steps)
    sheet = json.loads((given["sheet_dir"] / "2.json").read_text(encoding="utf-8"))
    sheet["questions"].append(asks("Town", "equals", ["Lahore"]))
    (given["sheet_dir"] / "2.json").write_text(json.dumps(sheet), encoding="utf-8")
    found = pair_row.row(**given)
    assert (found["zero_calls"], found["zero_calls_nothing_empty"]) == ("yes", "no")


def test_the_comparison_says_how_is_not_known_and_what_each_step_carries(tmp_path):
    given = pair(tmp_path)
    path = given["baseline2"]
    path.write_text(path.read_text(encoding="utf-8").replace(
        '"given": {"cv_lines": 3}', '"given": {"cv_lines": 3, "cv_chars": 812, "job_chars": 4000}'), encoding="utf-8")
    found = pair_row.row(**given)
    other = found["sides"]["baseline2"]
    assert (other["result"], other["how"], other["steps"]) == ("completed, how: not known", None, 1)
    said = pair_row.cell(other)
    assert "worked out" not in said and "1 steps" in said and "812 characters" in said and "4000 characters" in said
    assert "worked out 0" in pair_row.cell(found["sides"]["job2"])


def test_a_pair_that_never_pays_is_counted_in_the_summary(tmp_path):
    first = pair(tmp_path / "one")
    readings(first, 0, 0)
    pays = pair_row.row(**first)
    given = pair(tmp_path / "two")
    readings(given, 0, 0)
    add(given["folder"] / "runs" / "b.jsonl", ok=True, input_tokens=9000)  # our second dearer than theirs
    never = pair_row.row(**given)
    assert never["break_even"]["tokens"]["from"] == "never" and "cheaper never" in pair_row.line(never)
    all_ = pair_row.overall([pays, never])["all"]
    assert (all_["never"], all_["pairs"]) == (1, 2)
    assert all_["said"] == "cheaper from some application on in 1 of 2 pairs, never in 1"
    assert all_["usd"]["applications"] == 4 and all_["comparison_on_first_jobs"] == {"measured": 2}


@pytest.mark.parametrize("baseline", [False, True])
def test_a_question_that_names_the_company_is_matched_to_the_sheet(baseline):
    """Our log's first step of a box carries its key, "{company}" and all, and no label."""
    label = "Have you worked at Acme before?"
    key = "have you worked at {company} before"
    read = {"event": "step", "kind": "understand", "target": key, "method": "ai", "ok": True, "detail": {}}
    if baseline:
        lines = theirs(label, "Yes", "radio")
        lines[-1]["target"] = key
    else:
        lines = [read, ours(label, "Yes", "radio")[0] | {"target": key}]
    boxes = judge.baseline_boxes(lines, "Acme") if baseline else judge.agent_boxes(lines, {})
    found = judge.job(dict(SHEET, questions=[asks(label, "equals", ["No"])]), boxes, "Acme", True)
    assert found["result"] == "not completed: wrong: " + label and not found["not_on_sheet"]


def test_a_box_we_only_read_is_matched_by_its_key():
    read = {"event": "step", "kind": "understand", "target": "why {company}", "method": "ai", "ok": True, "detail": {}}
    found = judge.job(dict(SHEET, questions=[asks("Why Acme?", "written")]), judge.agent_boxes([read], {}), "Acme", True)
    assert found["rows"][0]["verdict"] == "empty" and not found["not_on_sheet"]


def test_a_new_written_answer_about_the_company_is_not_one_used_again():
    step = {"event": "step", "kind": "understand", "target": "why {company}", "method": "ai", "ok": True, "detail": {}}
    draft = {"event": "step", "kind": "fill", "target": "why {company}", "method": "draft", "ok": True,
             "detail": {"draft": True, "label": "Why Acme?", "occurrence": 0, "required": True}}
    call = {"event": "ai_call", "purpose": "essay", "prompt": json.dumps({"questions": [{"q": 0, "question": "Why Acme?"}]})}
    boxes = judge.agent_boxes([step, call, draft], {"why {company}|0": {"text": "Because."}})
    assert boxes[0]["again"] is False


def test_two_testers_may_rule_on_a_box_that_was_never_there():
    """A follow-up that only appears after another answer: rightly not there."""
    sheet = dict(SHEET, questions=[asks("If yes, where?", "written")])
    assert judge.job(sheet, [], "Acme", True)["result"] == "filled to the end, 1 to be judged"
    said = {"If yes, where?": ["right", "right"]}
    assert judge.job(sheet, [], "Acme", True, said)["result"] == "completed, 0 worked out"


@pytest.mark.parametrize("reason", ["I could not read this page in time. Try again.",
                                    "this company asks applicants not to use AI or automation: please do not",
                                    "your answers did not arrive, so nothing was filled. Run it again.",
                                    "this site shows a restriction, so I stopped: x", "the form is on another site: a.b",
                                    "this portal wants a human all the way", "several pages: tested up to page 2"])
def test_a_stop_before_the_end_is_not_to_the_end_even_with_submit_seen(reason):
    end = {"event": "run_end", "outcome": "needs_person", "reason": reason, "success": {"submit_reached": True}}
    assert judge.to_the_end([end]) is False


def test_a_row_saved_to_a_file_is_read_back_whatever_the_labels(tmp_path):
    """Step 6 of COUNTED_RUNS.md, as a shell does it: a label with signs no code page has."""
    given = pair(tmp_path, steps=filled("Name", "Robin") + filled("Où habitez-vous ✱ 空", "x"))
    readings(given, 0, 0)
    run = [sys.executable, "-m", "experiments.pair_row"]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    saved = tmp_path / "row1.txt"
    with saved.open("wb") as out:
        assert subprocess.run([*run, str(given["folder"]), "--sheets", str(given["sheet_dir"]), "--baseline2",
                               str(given["baseline2"]), "--repeat", str(given["repeat"]), "--baseline1",
                               str(given["baseline1"])], stdout=out, env=env, cwd=ROOT).returncode == 0
    wide = tmp_path / "row2.txt"  # Windows PowerShell's ">" writes UTF-16
    wide.write_text(saved.read_text(encoding="utf-8"), encoding="utf-16")
    for path in (saved, wide):
        done = subprocess.run([*run, "--all", str(path)], capture_output=True, env=env, cwd=ROOT)
        assert done.returncode == 0 and json.loads(done.stdout)["all"]["applications"] == 2


def readings(given, *tokens, purpose=None):
    """The CV's own log as the upload leaves it: its three calls, with these tokens."""
    purposes = [purpose] * 3 if purpose else ["cv", "cv_lines", "cv_check"]
    path = cv_log(given["folder"] / "cv-runs" / "u.jsonl", *purposes)
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    for line, n in zip(lines, tokens):
        line["input_tokens"] = n
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")


def test_behind_at_the_last_application_run_is_not_called_never(tmp_path):
    """S1: two applications were run; "never" is more than they can show."""
    given = pair(tmp_path)
    readings(given, 8000, 0)
    all_ = pair_row.overall([pair_row.row(**given)])["all"]
    assert all_["cheaper_from"] == "not within the 2 applications run"


def test_another_purpose_in_a_cv_log_stops_the_row(tmp_path):
    """S2: it was dropped from the sum without a word."""
    given = pair(tmp_path)
    readings(given, 5, 5, purpose="understand")
    with pytest.raises(judge.Refused, match="CV log"):
        pair_row.row(**given)


@pytest.mark.parametrize("lost", ["cv", "cv_lines", "cv_check"])
@pytest.mark.parametrize("how", ["missing", "unanswered", "in another folder"])
def test_c_is_whole_only_with_all_three_calls_answered_in_one_folder(tmp_path, lost, how):
    """S3: with one left out, C is too small."""
    given = pair(tmp_path)
    rest = [p for p in ("cv", "cv_lines", "cv_check") if p != lost]
    path = cv_log(given["folder"] / "cv-runs" / "u.jsonl", *rest)
    if how == "unanswered":
        path.write_text(path.read_text(encoding="utf-8") + cv_log(tmp_path / "x.jsonl", lost, ok=False)
                        .read_text(encoding="utf-8"), encoding="utf-8")
    named = [cv_log(tmp_path / "other" / "cv-runs" / "o.jsonl", lost)] if how == "in another folder" else []
    assert "C is not whole" in pair_row.row(**given, cv_log=named)["break_even"]["why_not"]


def test_a_cv_our_own_guard_refused_is_said_and_gives_no_saving(tmp_path):
    """qa1's dry pair: the row said "no reason given" and counted a saving against the comparison."""
    given = pair(tmp_path)
    readings(given, 0, 0)
    path = given["baseline2"]
    lines = path.read_text(encoding="utf-8").splitlines()
    error = "ControlError: only your own CV goes into a file box"
    view = {"number": 1, "fields": [{"label": "Name", "required": True, "control": "text", "value": "Robin"},
                                    {"label": "CV", "required": True, "control": "file", "value": ""}]}
    failed = {"event": "step", "kind": "fill", "target": "cv", "method": "set_value", "ok": False,
              "detail": {"control": "file", "expected": None, "actual": None, "error": error}}
    call = next(json.loads(x) for x in lines if '"ai_call"' in x) | {"prompt": json.dumps({"page": view})}
    # As logged: the view, the failed upload, and the view after it that shows the box empty.
    at = next(n for n, x in enumerate(lines) if '"ai_call"' in x)
    lines[at:at + 1] = [json.dumps(call), json.dumps(failed), json.dumps(call)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sheet = json.loads((given["sheet_dir"] / "2.json").read_text(encoding="utf-8"))
    sheet["questions"].append(asks("CV", "file", ["cv.pdf"]))
    (given["sheet_dir"] / "2.json").write_text(json.dumps(sheet), encoding="utf-8")
    found = pair_row.row(**given)
    other = found["sides"]["baseline2"]
    assert error in str(other["empty"]) + str(other["rows"])
    assert any("our own guard" in said for said in other["outside_the_plan"])
    assert found["saving"]["against_baseline2"]["whole"]["percent"] is None
    assert "void: our tool stopped the comparison" in found["break_even"]["why_not"]


def steps_of_the_comparison(path, *tokens):
    """The comparison's run as it goes: one call a step."""
    lines = path.read_text(encoding="utf-8").splitlines()
    at = next(n for n, x in enumerate(lines) if '"ai_call"' in x)
    call = json.loads(lines[at])
    for n in reversed(tokens[1:]):
        lines.insert(-1, json.dumps(call | {"input_tokens": n, "list_cost_usd": n / 1000}))
    lines[at] = json.dumps(call | {"input_tokens": tokens[0], "list_cost_usd": tokens[0] / 1000})
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_the_comparisons_first_job_is_assumed_at_one_call_not_at_its_whole_second_run(tmp_path):
    """D1: with two calls, only the first counts for a first job that was not run."""
    given = pair(tmp_path)
    given.pop("baseline1").unlink()
    readings(given, 0, 0)
    steps_of_the_comparison(given["baseline2"], 4735, 4903)
    even = pair_row.row(**given)["break_even"]
    assert even["first_comparison"] == "assumed"
    assert even["tokens"]["theirs"] == [4735, 4735 + 9638] and even["usd"]["theirs"][0] == pytest.approx(4.735)
    assert even["tokens"]["from"] == 1 and even["tokens"]["ours"][0] == 960


@pytest.mark.parametrize("error", ["ControlError: only your own CV goes into a file box",
                                   "ControlError: a control the agent could not open"])
def test_a_fill_of_the_comparison_our_tool_stopped_voids_it(tmp_path, error):
    """D3."""
    given = pair(tmp_path)
    readings(given, 0, 0)
    failed = {"event": "step", "kind": "fill", "target": "name", "method": "set_value", "ok": False,
              "detail": {"control": "text", "expected": None, "actual": None, "error": error}}
    path = given["baseline2"]
    lines = path.read_text(encoding="utf-8").splitlines()
    lines.insert(-1, json.dumps(failed))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    found = pair_row.row(**given)
    assert found["sides"]["baseline2"]["result"] == "void: our tool stopped the comparison"
    assert found["saving"]["against_baseline2"]["whole"]["percent"] is None
    assert "void" in found["break_even"]["why_not"]


def test_reading_alone_is_not_given_where_job_2_read_inside_the_writing_call(tmp_path):
    step = {"kind": "fill", "target": "why", "method": "draft", "ok": True, "page": 0,
            "detail": {"draft": True, "picked": True, "required": False, "occurrence": 0, "label": "Why"}}
    given = pair(tmp_path, steps=filled("Name", "Robin") + [step])
    (given["folder"] / "runs" / "b").mkdir()
    (given["folder"] / "runs" / "b" / "drafts.json").write_text(json.dumps({"why|0": {"text": "Because."}}),
                                                                encoding="utf-8")
    ways = pair_row.row(**given)["saving"]["against_job1"]
    assert "inside its writing call" in ways["reading"]["why_not"]
