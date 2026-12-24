"""A site that rewrites a typed location in its own spelling still holds it; another place does not."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("rewritten,held", [
    ("San Francisco, CA, USA", True),  # as seen on a public form
    ("San Francisco, Cordoba, Argentina", False),
    ("South San Francisco, CA, USA", False),
])
def test_the_location_the_site_wrote_its_own_way(tmp_path, monkeypatch, rewritten, held):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "current_location"}, "options": {}}
        for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"current_location": "San Francisco, California, United States"}
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = ('<form><label for="s">Current location*</label><input id="s" required '
            f'onblur="this.value = \'{rewritten}\'"><button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        # Our own place in the site's spelling stays. Another place the site wrote over ours is not left standing:
        # picking the right one is tried, and with nothing to pick the box is emptied and named on the card.
        assert page.locator("#s").input_value() == (rewritten if held else "")
    assert (end["outcome"] == "ready") is held, end["reason"]
    card = view.summary(read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0])
    assert [q["label"] for q in card["open"]] == ([] if held else ["Current location*"])
