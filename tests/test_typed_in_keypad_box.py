"""What the person typed goes into a box that only asks for the number keys: a phone, a postal code, a date."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("typed", ["+1 415 555 0132", "94103-1234", "02/01/2027", "165000"])
def test_a_typed_answer_is_put_in_as_typed(tmp_path, monkeypatch, typed):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["answer_book"] = {"zorp|boards.greenhouse.io|acme robotics": typed}
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = ('<title>Join us</title><h1>Join us</h1><script type="application/ld+json">{"@context":"https://schema.org",'
            '"@type":"JobPosting","title":"Join us","hiringOrganization":{"@type":"Organization","name":"Acme Robotics"}}'
            '</script><form><label for="s">Zorp*</label><input id="s" inputmode="numeric" required>'
            '<button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        assert page.locator("#s").input_value() == typed
    assert end["outcome"] == "ready", end["reason"]
