"""A site that rewrites a typed location in its own spelling still holds it; another place does not."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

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
        assert page.locator("#s").input_value() == rewritten  # never overwritten
    assert (end["outcome"] == "ready") is held, end["reason"]
