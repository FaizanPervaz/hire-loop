"""What the app needs from a run: a private folder, the run id first, a live picture (systemdesign §14)."""

import argparse
import contextlib
import json
import shutil
from pathlib import Path

import pytest

from hireloop import agent, cli
from hireloop.browser import open_page
from tests.test_agent import FORM

ROOT = Path(__file__).resolve().parents[1]


def home_with_profile(tmp_path):
    (tmp_path / "home").mkdir()
    shutil.copy(ROOT / "profiles" / "test.json", tmp_path / "home" / "profile.json")
    shutil.copy(ROOT / "profiles" / "resume.pdf", tmp_path / "home" / "resume.pdf")
    return tmp_path / "home"


def test_home_chooses_the_profile_cache_and_runs(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(agent, "command", lambda args: seen.update(vars(args)) or 0)
    assert cli.main(["run", "https://x.test/j", "--home", str(tmp_path)]) == 0
    assert [Path(seen[name]) for name in ("profile", "cache", "runs")] == [
        tmp_path / "profile.json", tmp_path / "cache", tmp_path / "runs"]


def test_a_home_inside_a_git_folder_is_refused(tmp_path, capsys):
    (tmp_path / ".git").mkdir()
    assert cli.main(["run", "https://x.test/j", "--home", str(tmp_path / "private")]) == 3
    assert "private folder" in capsys.readouterr().err


def test_the_run_id_is_the_first_line_and_the_picture_is_there(tmp_path, capsys, monkeypatch):
    home = home_with_profile(tmp_path)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM.replace(
            '<input id="question_2">', '<input id="question_2" required><label for="s">Blorp shift*</label>'
            '<select id="s" required><option value="">Choose</option><option>Early</option><option>Late</option>'
            '</select>'), content_type="text/html"))
        monkeypatch.setattr(agent, "open_page", lambda **kwargs: contextlib.nullcontext(page))
        monkeypatch.setattr(agent.ai, "ask", lambda **kwargs: {"answers": []})
        args = argparse.Namespace(url="https://boards.greenhouse.io/embed/job_app?for=acme&token=1", home=str(home),
                                  profile=str(home / "profile.json"), cache=str(home / "cache"),
                                  runs=str(home / "runs"), no_ai=False, headed=False, assist=False)
        agent.command(args)
        offline = page.evaluate("navigator.onLine") is False
    first = capsys.readouterr().out.splitlines()[0]
    assert (home / "runs" / f"{first}.jsonl").is_file() and (home / "runs" / first / "live.png").is_file()
    assert offline
    kept = list((home / "structures" / "greenhouse").glob("*-0.json"))
    assert len(kept) == 1 and "First Name" in kept[0].read_text(encoding="utf-8")
    steps = [json.loads(line) for line in (home / "runs" / f"{first}.jsonl").read_text(encoding="utf-8").splitlines()]
    opened = [s["detail"] for s in steps if s.get("kind") == "answer" and s["detail"].get("why")]
    assert ["Early", "Late"] in [d.get("options") for d in opened]


def test_a_question_that_carries_the_applicants_details_is_not_sent_to_the_ai(monkeypatch, tmp_path):
    asked = []

    def ask(**kwargs):
        asked.extend(q["label"] for q in json.loads(kwargs["prompt"])["questions"])
        return {"answers": []}

    monkeypatch.setattr(agent.ai, "ask", ask)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM.replace(
            "Zorp preference", "Is jordan.sample@example.com still your zorp address?"), content_type="text/html"))
        agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "cache",
                  runs_dir=tmp_path / "runs", profile_path=ROOT / "profiles" / "test.json")
    assert not any("jordan" in label.casefold() for label in asked)


@pytest.mark.parametrize("label,options", [
    ("Is https://jordan-sample.example.com still your zorp site?", ""),
    ("Which zorp mail do you use?", "<option>jordan.sample@example.com</option><option>Other</option>"),
])
def test_no_link_or_option_of_the_applicant_reaches_the_ai(monkeypatch, tmp_path, label, options):
    asked = []
    monkeypatch.setattr(agent.ai, "ask", lambda **kwargs: asked.append(kwargs["prompt"]) or {"answers": []})
    box = f'<label for="z">{label}</label>' + (f'<select id="z">{options}</select>' if options else '<input id="z">')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM.replace(
            '<label for="question_2">Zorp preference</label><input id="question_2">', box), content_type="text/html"))
        agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "cache",
                  runs_dir=tmp_path / "runs", profile_path=ROOT / "profiles" / "test.json")
    assert not any("jordan" in prompt.casefold() for prompt in asked)


def test_a_wording_sent_once_is_never_sent_again_even_if_its_saved_reading_is_refused(monkeypatch, tmp_path):
    asked = []

    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        asked.append([q["label"] for q in questions])
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "how_heard"}} for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        for attempt in range(2):
            if attempt:  # a later guard may refuse what was saved; the text must still not be sent again
                monkeypatch.setattr(agent.meanings, "guard", lambda field, proposed: agent.meanings.UNKNOWN)
            agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "cache",
                      runs_dir=tmp_path / "runs", profile_path=ROOT / "profiles" / "test.json")
    assert sum("Zorp preference" in batch for batch in asked) == 1
