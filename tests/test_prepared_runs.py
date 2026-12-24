"""qa1's list for the counted runs: answers from a file, one command for the folder, a row that reads."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from experiments import pair_folder, pair_row
from experiments.score import score_run
from hireloop import agent, baseline, cli, prepared, profile as profiles
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.types import Job
from tests.test_counted_runs import ONE, TWO, filled, log, pair

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Which zorp do you hold?"
FORM = (f'<form><label for="z">{QUESTION} *</label><input id="z" required>'
        '<label><input type="checkbox" id="a" required> I agree to the zorp policy.</label>'
        '<button>Submit application</button></form>')


def answers(tmp_path, data) -> Path:
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_the_repeat_takes_the_answers_by_question_text(tmp_path, monkeypatch):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    given = answers(tmp_path, {QUESTION: "A blue one", "I agree to the zorp policy.": "Yes"})
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=ROOT / "profiles" / "test.json", answers=given)
        assert (page.locator("#z").input_value(), page.locator("#a").is_checked()) == ("A blue one", True)
    assert end["outcome"] == "ready", end["reason"]


def test_a_company_has_its_own_answers_and_a_real_person_none(tmp_path):
    data = prepared.load(answers(tmp_path, {"Why us?": "Any", "companies": {"Acme": {"Why us?": "Theirs"}}}))
    assert prepared.for_company(data, "Acme")["Why us?"] == "Theirs"
    assert prepared.for_company(data, "Other")["Why us?"] == "Any"
    with pytest.raises(ValueError):
        prepared.load(answers(tmp_path, {"Why us?": ["a list"]}))
    real = tmp_path / "real.json"
    real.write_text(json.dumps({"schema": 1, "fictional": False}), encoding="utf-8")
    with pytest.raises(ValueError, match="invented"):
        prepared.invented_only(real)


def test_both_commands_take_the_file():
    for command in ("run", "baseline"):
        assert cli.build_parser().parse_args([command, "u", "--answers", "a.json"]).answers == "a.json"


def filled_list(tmp_path) -> Path:
    """LIST as the app leaves it after the upload and the saved details."""
    listed = tmp_path / "LIST"
    (listed / "cv-runs").mkdir(parents=True)
    sha = hashlib.sha256(b"%PDF-1.4").hexdigest()
    (listed / "cv.pdf").write_bytes(b"%PDF-1.4")
    shutil.copy(ROOT / "profiles" / "test.json", listed / "profile.json")
    (listed / "cv.lines.json").write_text(json.dumps(
        {"sha256": sha, "lines": [{"n": 0, "text": "Built a site", "kind": "job", "not_done": False}]}), encoding="utf-8")
    (listed / "cv.sentences.json").write_text(json.dumps(
        {"sha256": sha, "sentences": [{"line": 0, "text": "I built a site."}]}), encoding="utf-8")
    (listed / "cv-runs" / "a.jsonl").write_text("".join(
        json.dumps({"event": "ai_call", "purpose": kind, "ok": True}) + "\n" for kind in ("cv", "cv_lines", "cv_check")),
        encoding="utf-8")
    return listed


def sheet_in(tmp_path) -> Path:
    sheet = tmp_path / "backend.json"
    sheet.write_text("{}", encoding="utf-8")
    return sheet


def test_one_command_makes_the_pair_folder_and_the_repeat(tmp_path, capsys):
    listed, sheet = filled_list(tmp_path), sheet_in(tmp_path)
    folder = tmp_path / "pair"
    assert pair_folder.main([str(folder), "--list", str(listed), "--sheets", str(sheet)]) == 0
    saved = json.loads((folder / "app" / "profile.json").read_text(encoding="utf-8"))
    assert saved["facts"]["resume"] == str((folder / "app" / "cv.pdf").resolve())
    assert (folder / "sheets" / "backend.json").is_file() and not (folder / "answers.json").exists()
    said = capsys.readouterr().out
    for name in ("cv.lines.json", "cv.sentences.json"):
        assert (folder / "app" / name).read_bytes() == (listed / name).read_bytes()
    for name in ("profile.json", "cv.lines.json", "cv.sentences.json"):  # of LIST, as sealed, not of the pair's copy
        assert f"sha256 {hashlib.sha256((listed / name).read_bytes()).hexdigest()}  {name}" in said
    for name in ("cache/x.json", "runs/r.jsonl", "hireloop.db"):
        (folder / "app" / name).parent.mkdir(exist_ok=True)
        (folder / "app" / name).write_text("x", encoding="utf-8")
    assert pair_folder.main([str(folder), "--repeat"]) == 0
    assert (folder / "repeat" / "cache" / "x.json").is_file() and (folder / "repeat" / "cv.sentences.json").is_file()
    assert not (folder / "repeat" / "runs").exists() and not (folder / "repeat" / "hireloop.db").exists()
    said = capsys.readouterr().out
    assert "--no-ai" in said and "--answers" not in said


@pytest.mark.parametrize("spoil,why", [
    ("profile.json", "profile.json"), ("cv.pdf", "cv.pdf"), ("cv.lines.json", "cv.lines.json"),
    ("cv.sentences.json", "cv.sentences.json"), ("another cv", "not made from the CV"),
    ("changed", "changed or struck"), ("struck", "changed or struck"),
])
def test_a_list_folder_with_something_missing_or_changed_makes_no_pair(tmp_path, spoil, why):
    """arch: a missing file stops, never "found beside"; a sentence the person changed or struck stops."""
    listed, sheet = filled_list(tmp_path), sheet_in(tmp_path)
    if spoil == "another cv":
        (listed / "cv.pdf").write_bytes(b"%PDF-1.4 another")
    elif spoil == "changed":
        (listed / "cv.sentences.yours.json").write_text('{"changed": {"Built a site": "I did it all."}, "struck": []}')
    elif spoil == "struck":
        (listed / "cv.sentences.yours.json").write_text('{"changed": {}, "struck": ["Built a site"]}')
    else:
        (listed / spoil).unlink()
    with pytest.raises(SystemExit, match=why):
        pair_folder.main([str(tmp_path / "pair"), "--list", str(listed), "--sheets", str(sheet)])
    assert not (tmp_path / "pair").exists()


def test_the_row_has_a_header_and_says_when_answers_were_given(tmp_path):
    given = pair(tmp_path)
    path = given["baseline2"]
    path.write_text(path.read_text(encoding="utf-8").replace('"agent": "baseline"', '"agent": "baseline", "answers_given": 2'),
                    encoding="utf-8")
    found = pair_row.row(**given)
    assert found["sides"]["baseline2"]["outside_the_plan"] == ["2 answers given for this job"]
    assert found["saving"]["against_baseline2"]["whole"]["percent"] is None
    header, rule, line = pair_row.table(found).splitlines()
    assert header.count("|") == rule.count("|") == line.count("|") and "job 2" in header


def test_a_box_that_may_stay_empty_is_right_when_empty(tmp_path):
    path = log(tmp_path / "app", "x", ONE, record=False, steps=[
        {"kind": "answer", "target": "portfolio link", "method": "skip", "ok": False, "page": 0, "detail": {}}])
    sheet = {"url": ONE, "site_type": "greenhouse", "company": "acme", "job_id": "1", "questions": [
        {"label": "Portfolio link", "check": "one_of", "expected": ["https://me.example", ""], "required": False}]}
    assert score_run(path, [sheet])["counts"]["right"] == 1


def test_the_baseline_gets_the_file_by_question_text():
    me = profiles.load(ROOT / "profiles" / "test.json")
    one = baseline.Baseline(None, "u", me, ROOT / "profiles" / "test.json", None)
    one.given = {"Why us?": "Because.", "I agree to the zorp policy.": "Yes",
                 "companies": {"Acme": {"Why us?": "Acme."}}}
    answers_, agreed = one.prepared(Job("u", "x", "acme", "1", "US", "Acme"))
    assert answers_["Why us?"] == "Acme." and agreed == ["I agree to the zorp policy."]


def pair_of_folders(tmp_path) -> Path:
    folder = tmp_path / "pair"
    assert pair_folder.main([str(folder), "--list", str(filled_list(tmp_path)), "--sheets", str(sheet_in(tmp_path))]) == 0
    assert pair_folder.main([str(folder), "--repeat"]) == 0
    return folder


@pytest.mark.parametrize("home", ["app", "repeat"])
def test_each_folder_of_a_pair_may_upload_its_own_cv(tmp_path, home):
    """qa1's dry pair: the copy still named the first folder's CV, so the comparison could never upload it."""
    path = pair_of_folders(tmp_path) / home / "profile.json"
    one = baseline.Baseline(None, "u", profiles.load(path), path, None)
    assert one.own_file(one.profile.facts["resume"]) == (path.parent / "cv.pdf").resolve()


@pytest.mark.parametrize("home,broken", [
    ("repeat", "the other folder's CV"), ("app", "the other folder's CV"), ("repeat", "no cv"), ("repeat", "no lines"),
])
def test_the_check_before_a_run_refuses_a_folder_that_would_spoil_it(tmp_path, capsys, home, broken):
    folder = pair_of_folders(tmp_path)
    assert pair_folder.check(folder) == ["app", "repeat"]
    here = folder / home
    if broken == "no cv":
        (here / "cv.pdf").unlink()
    elif broken == "no lines":
        (here / "cv.lines.json").unlink()
    else:
        person = json.loads((here / "profile.json").read_text(encoding="utf-8"))
        person["facts"]["resume"] = str(folder / ("app" if home == "repeat" else "repeat") / "cv.pdf")
        (here / "profile.json").write_text(json.dumps(person), encoding="utf-8")
    with pytest.raises(SystemExit, match=home):
        pair_folder.check(folder)


def test_the_check_of_no_folder_refuses(tmp_path):
    with pytest.raises(SystemExit):
        pair_folder.main([str(tmp_path / "nothing"), "--check"])


FILE_FORM = ('<form><label for="c">Resume/CV*</label><input id="c" type="file" required>'
             '<button>Submit application</button></form>')


def test_the_comparison_uploads_the_cv_in_the_folder_the_repeat_made(tmp_path, monkeypatch):
    """D2: a real file box, in DIR/repeat as pair_folder --repeat leaves it."""
    home = pair_of_folders(tmp_path) / "repeat"
    replies = iter([{"actions": [{"do": "fill", "field": 0, "value": "resume"}, {"do": "done"}]}])
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: next(replies))
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FILE_FORM, content_type="text/html"))
        end = baseline.run(page, "https://jobs.example.test/1", profile_path=home / "profile.json",
                           runs_dir=home / "runs")
        assert page.evaluate("document.getElementById('c').files[0].name") == "cv.pdf"
    lines = read_run(home / "runs" / f"{end['run_id']}.jsonl")[0]
    filled_ = next(x for x in lines if x.get("event") == "step" and x.get("kind") == "fill")
    assert filled_["ok"] and not filled_["detail"]["error"]


def ready(tmp_path, monkeypatch):
    """A folder that passes the whole check before a load, and the arguments for it."""
    folder = pair_of_folders(tmp_path)
    links = [ONE, TWO]
    for n, url in enumerate(links):
        (folder / "sheets" / f"{n}.json").write_text(json.dumps({"url": url, "questions": []}), encoding="utf-8")
    (folder / "sheets" / "backend.json").unlink()
    monkeypatch.setattr(pair_folder, "uncommitted", lambda: "")
    args = [str(folder), "--check", "--links", *links, "--cv-log", str(tmp_path / "LIST" / "cv-runs")]
    return folder, args


def test_a_ready_folder_passes_the_check(tmp_path, monkeypatch, capsys):
    _, args = ready(tmp_path, monkeypatch)
    assert pair_folder.main(args) == 0
    assert "checked: app, repeat" in capsys.readouterr().out


@pytest.mark.parametrize("spoil,why", [
    ("two logs", "once"), ("uncommitted", "uncommitted"), ("in git", "git folder"), ("no sheet", "no sheet"), ("no links", "--links"),
    ("no log", "--cv-log"), ("empty log", "CV reading"), ("no check in log", "check of the sentences"),
    ("no sentences", "usable sentence"), ("sentence changed", "changed or struck"), ("other sentences", "not the same"), ("no usable line", "usable"),
    ("other profile", "not the same"), ("real person", "invented"),
])
def test_the_check_before_a_load_stops_and_says_why(tmp_path, monkeypatch, capsys, spoil, why):
    """D4."""
    folder, args = ready(tmp_path, monkeypatch)
    path = folder / "repeat" / "profile.json"
    person = json.loads(path.read_text(encoding="utf-8"))
    if spoil == "two logs":
        args += args[-2:]
    elif spoil == "no check in log":
        log = tmp_path / "LIST" / "cv-runs" / "a.jsonl"
        log.write_text("".join(log.read_text(encoding="utf-8").splitlines(True)[:2]), encoding="utf-8")
    elif spoil == "no sentences":
        (folder / "repeat" / "cv.sentences.json").unlink()
    elif spoil == "sentence changed":
        (folder / "app" / "cv.sentences.yours.json").write_text('{"changed": {}, "struck": ["Built a site"]}')
    elif spoil == "other sentences":
        path_ = folder / "repeat" / "cv.sentences.json"
        path_.write_text(path_.read_text(encoding="utf-8").replace("I built a site.", "I built two."), encoding="utf-8")
    elif spoil == "uncommitted":
        monkeypatch.setattr(pair_folder, "uncommitted", lambda: " M hireloop/agent.py")
    elif spoil == "in git":
        (tmp_path / ".git").mkdir()
    elif spoil == "no sheet":
        (folder / "sheets" / "1.json").unlink()
    elif spoil == "no links":
        args = [str(folder), "--check"]
    elif spoil == "no log":
        args = args[:-2]
    elif spoil == "empty log":
        (tmp_path / "LIST" / "cv-runs" / "a.jsonl").write_text("", encoding="utf-8")
    elif spoil == "no usable line":
        made = json.loads((folder / "repeat" / "cv.lines.json").read_text(encoding="utf-8"))
        made["lines"][0]["not_done"] = True
        (folder / "repeat" / "cv.lines.json").write_text(json.dumps(made), encoding="utf-8")
    else:
        if spoil == "real person":
            person["fictional"] = False
        else:
            person["facts"]["city"] = "Elsewhere"
        path.write_text(json.dumps(person), encoding="utf-8")
    try:
        code = pair_folder.main(args)
    except (SystemExit, ValueError) as stopped:
        said = f"{stopped} {capsys.readouterr().err}"
    else:
        said = f"passed with {code}"
    assert why in said
