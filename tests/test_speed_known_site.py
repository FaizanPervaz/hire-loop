"""On a site seen before the agent waits for the thing itself, and loses nothing that comes late."""

import json
import time
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]
URL = "https://jobs.example.test/jobs/1"
FORM = ('<form><label for=email>Email*</label><input id=email required>'
        '<label for=alt>Other email</label><input id=alt><label for=third>Spare email</label><input id=third>'
        '<button>Submit application</button></form>')


def job_page(form_after=0, banner_after=None):
    banner = "" if banner_after is None else (
        "setTimeout(() => document.body.insertAdjacentHTML('beforeend', '<div class=cookie-banner>We use cookies."
        "<button onclick=\"window.declined = 1; this.parentElement.remove()\">Reject all</button></div>'), %d);" % banner_after)
    return (f'<title>Job</title><h1>Job</h1><button id=apply>Apply</button><div id=here></div><script>{banner}'
            f"document.getElementById('apply').onclick = () => setTimeout(() => "
            f"{{ document.getElementById('here').innerHTML = {json.dumps(FORM)}; }}, {form_after});</script>")


def apply(page, tmp_path, body):
    page.unroute_all()
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    started = time.monotonic()
    end = agent.run(page, URL, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", profile_path=ROOT / "profiles" / "test.json")
    return end, time.monotonic() - started, page.locator("#email").input_value(), page.evaluate("window.declined || 0")


@pytest.fixture
def scripted(monkeypatch):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "email"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})


def test_the_second_time_does_not_wait_for_a_form_that_needs_its_button(tmp_path, scripted):
    with open_page() as page:
        first, *_ = apply(page, tmp_path, job_page())
    with open_page() as page:  # every run has a window of its own: what a run seals stays sealed in it
        again, seconds, email, _ = apply(page, tmp_path, job_page())
    assert first["outcome"] == again["outcome"] == "ready" and email
    assert seconds < 12, seconds  # it was over 23


def test_a_form_that_comes_late_after_the_button_and_a_late_banner_are_not_missed(tmp_path, scripted):
    with open_page() as page:
        apply(page, tmp_path, job_page())
    with open_page() as page:
        again, _, email, declined = apply(page, tmp_path, job_page(form_after=3000, banner_after=1200))
    assert again["outcome"] == "ready" and email and declined == 1, again["reason"]
