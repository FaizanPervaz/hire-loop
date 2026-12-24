"""What a box cannot hold as it is, is left open: never shortened or run together, and the read-back sees it."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
DIGITS = "this.value = this.value.replace(/\\D/g, '')"


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def apply(page, tmp_path, monkeypatch, meaning, box, **facts):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": meaning}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= facts
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = f'<form><label for="s">Zorp*</label>{box}<button>Submit application</button></form>'
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
    end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                    runs_dir=tmp_path / "r", profile_path=person)
    return page.locator("#s").input_value(), end


@pytest.mark.parametrize("meaning,facts,box", [
    ("salary_expectation", {"salary_expectation": "150000-180000"}, f'<input id="s" oninput="{DIGITS}" required>'),
    ("salary_expectation", {"salary_expectation": "150000-180000 USD per year"},
     f'<input id="s" maxlength="12" oninput="{DIGITS}" required>'),
    ("phone", {"phone": "+1 415 555 0134"}, '<input id="s" type="tel" maxlength="9" required>'),
    ("email", {"email": "robin.example@example.com"}, '<input id="s" maxlength="10" required>'),
    ("start_date", {"start_date": "2027-01-15"},
     '<input id="s" oninput="this.value = this.value.slice(0, 4)" required>'),
], ids=["range run together", "range filtered and cut", "phone cut", "text cut", "date cut"])
def test_the_box_is_left_empty_and_the_run_is_not_ready(page, tmp_path, monkeypatch, meaning, facts, box):
    held, end = apply(page, tmp_path, monkeypatch, meaning, box, **facts)
    assert held == ""
    assert end["outcome"] == "needs_person" and "does not take the answer" in end["reason"], end["reason"]


@pytest.mark.parametrize("meaning,facts,box,shown", [
    ("phone", {"phone": "+1 415 555 0134"}, f'<input id="s" type="tel" oninput="{DIGITS}" required>', "14155550134"),
    ("salary_expectation", {"salary_expectation": "165000"},
     '<input id="s" oninput="this.value = this.value.replace(/,/g, \'\').replace(/(\\d)(?=(\\d{3})+$)/g, \'$1,\')" required>',
     "165,000"),
], ids=["phone without marks", "thousands marks added"])
def test_the_same_value_written_the_boxs_way_stays(page, tmp_path, monkeypatch, meaning, facts, box, shown):
    held, _ = apply(page, tmp_path, monkeypatch, meaning, box, **facts)
    assert held == shown
