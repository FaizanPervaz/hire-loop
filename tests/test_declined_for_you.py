"""A voluntary question in words no rule reads is declined, only where declining can state nothing false."""

import json
from pathlib import Path

import pytest

from hireloop import agent, summary
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]
VOI = "Gender identity / Geschlechtsidentität / Identité de genre*Required 🇬🇧 – This information is used only for statistics"
OPTIONS = ["Woman", "Man", "Non-binary", "Prefer not to say"]


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def apply(page, tmp_path, monkeypatch, label, options, declines=True):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    if not declines:
        data["facts"] = {k: v for k, v in data["facts"].items()
                         if k not in ("gender", "race_ethnicity", "veteran_status", "disability_status", "decline_voluntary")}
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(data), encoding="utf-8")
    radios = "".join(f'<label><input type="radio" name="q" value="{n}" required>{o}</label>' for n, o in enumerate(options))
    body = f"<form><fieldset><legend>{label}</legend>{radios}</fieldset><button>Submit application</button></form>"
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html; charset=utf-8"))
    end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                    runs_dir=tmp_path / "r", profile_path=profile)
    chosen = page.locator("input[name=q]:checked")
    steps = [x for x in read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    return (int(chosen.get_attribute("value")) if chosen.count() else None), end, "\n".join(summary.lines(steps))


def test_the_one_plain_decline_option_is_picked_and_said(page, tmp_path, monkeypatch):
    chosen, end, listed = apply(page, tmp_path, monkeypatch, VOI, OPTIONS)
    assert chosen == 3 and end["outcome"] == "ready", end["reason"]
    assert "Declined for you" in listed


@pytest.mark.parametrize("label,options,declines", [
    (VOI, ["Woman", "Prefer not to say", "I don't wish to answer"], True),  # two that decline
    ("What salary do you expect?*", ["50 000", "90 000", "Prefer not to say"], True),
    ("Will you need visa sponsorship? (all genders welcome)*", ["Yes", "No", "Prefer not to say"], True),
    ("Do you consent to us storing your gender?*", ["Yes", "Prefer not to say"], True),
    (VOI, OPTIONS, False),  # the person has not chosen to decline
], ids=["two", "pay", "work status", "consent", "not chosen"])
def test_anything_else_is_the_persons_to_answer(page, tmp_path, monkeypatch, label, options, declines):
    chosen, end, _ = apply(page, tmp_path, monkeypatch, label, options, declines)
    assert chosen is None and end["outcome"] == "needs_person"
