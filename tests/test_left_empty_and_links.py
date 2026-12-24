"""An emptied optional box is named; a link the site writes with https:// is the same link."""

import json
from pathlib import Path

import pytest

from hireloop import agent, summary
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]


def apply(tmp_path, monkeypatch, meaning, box, facts):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": meaning}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= facts
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    # A box counts as optional only on a form that marks what is required.
    other = "" if "required" in box else '<label for="o">Other*</label><input id="o" required>'
    form = f'<form><label for="s">Zorp</label>{box}{other}<button>Submit application</button></form>'
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/apply", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        held = page.locator("#s").input_value()
    steps = [x for x in read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    return held, end, "\n".join(summary.lines(steps))


def test_an_optional_box_that_was_emptied_is_in_the_end_list(tmp_path, monkeypatch):
    held, _, listed = apply(tmp_path, monkeypatch, "email", '<input id="s" maxlength="8">',
                            {"email": "robin.example@example.com"})
    assert held == "" and "Left empty: the box does not take the answer as it is: Zorp" in listed


@pytest.mark.parametrize("written,ready", [("'https://' + this.value", True), ("'https://' + this.value + '/'", True),
                                           ("'https://other.example/' + this.value", False)])
def test_a_link_written_the_sites_way_is_the_same_link(tmp_path, monkeypatch, written, ready):
    held, end, _ = apply(tmp_path, monkeypatch, "website",
                         f'<input id="s" onblur="this.value = {written}" required>', {"website": "robin.example.com"})
    assert (end["outcome"] == "ready") is ready, (held, end["reason"])
