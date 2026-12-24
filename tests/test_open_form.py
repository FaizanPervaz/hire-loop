"""A job page whose form appears only after Apply or an Application tab (failure 006)."""

import json

import pytest

from hireloop import agent
from hireloop.browser import open_page
from hireloop.controls import Controls

FORM = """<form><label for="first_name">First Name*</label><input id="first_name" required>
  <label for="email">Email*</label><input id="email" type="email" required><button>Submit application</button></form>"""


def job(opener, hidden=FORM):
    return (f'<!doctype html><title>Engineer at Acme</title><h1>Engineer</h1>{opener}<div id="box" hidden>{hidden}</div>'
            "<script>window.open_ = () => { document.getElementById('box').hidden = false; window.opened = "
            "(window.opened || 0) + 1; };</script>")


@pytest.fixture(scope="module")
def browser_page():
    with open_page() as opened:
        yield opened


def controls(page, html):
    page.goto("about:blank")
    page.set_content(html)
    page.evaluate("() => 0")
    return Controls(page, timeout_ms=1500)


@pytest.mark.parametrize("opener", [
    '<div role="tablist"><button role="tab">Overview</button><button role="tab" onclick="open_()">Application</button></div>',
    '<button type="button" onclick="open_()">Apply Now</button>',
    '<button onclick="open_()"><span>Apply for this job</span></button>',
    '<div role="button" onclick="open_()">Apply</div>',
])
def test_a_plain_apply_or_application_control_opens_the_form_once(browser_page, opener):
    tool = controls(browser_page, job(opener))
    assert tool.open_form()
    assert browser_page.locator("#first_name").is_visible()


@pytest.mark.parametrize("html", [
    # Apply sits on the form itself and would send it.
    '<form><input id="email" type="email"><button onclick="window.sent=1">Apply</button></form>',
    '<input type="email" id="email"><textarea></textarea><button type="button" onclick="window.sent=1">Apply</button>',
    job('<button onclick="window.sent=1">Apply and send</button>'),
    job('<button onclick="window.sent=1">Submit application</button>'),
    job('<form><button onclick="window.sent=1">Apply now</button></form>'),
    "<p>No way in</p>",
])
def test_nothing_else_is_clicked(browser_page, html):
    tool = controls(browser_page, html)
    assert tool.open_form() is None
    assert browser_page.evaluate("window.sent || window.opened || 0") == 0


def run_on(page, body, tmp_path, no_ai=True):
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    try:
        return agent.run(page, "https://careers.acme.test/jobs/1", cache_dir=tmp_path / "cache",
                         runs_dir=tmp_path / "runs", profile_path="profiles/test.json", no_ai=no_ai)
    finally:
        page.unroute("**/*")


def test_a_run_opens_the_form_and_fills_it(browser_page, tmp_path):
    end = run_on(browser_page, job('<button type="button" onclick="open_()">Apply Now</button>'), tmp_path)
    assert (end["outcome"], end["reason"]) == ("ready", None) and browser_page.locator("#email").input_value()


def test_a_page_with_no_way_in_says_so(browser_page, tmp_path):
    end = run_on(browser_page, "<h1>Engineer</h1>", tmp_path)
    assert end["outcome"] == "failed" and "no plain Apply" in end["reason"]


INTERESTED = job('<button type="button" onclick="open_()">I am interested</button>'
                 '<button type="button" onclick="window.sent=1">Send to a friend</button>')


def picks(monkeypatch, name):
    offered = []

    def ask(**kwargs):
        controls_offered = json.loads(kwargs["prompt"])["controls"]
        offered.append([c["name"] for c in controls_offered])
        return {"n": next(c["n"] for c in controls_offered if c["name"] == name)}

    monkeypatch.setattr(agent.ai, "ask", ask)
    return offered


def test_an_unfamiliar_opener_is_picked_by_one_call_and_remembered(browser_page, monkeypatch, tmp_path):
    offered = picks(monkeypatch, "I am interested")
    first = run_on(browser_page, INTERESTED, tmp_path, no_ai=False)
    assert (first["outcome"], first["reason"]) == ("ready", None)
    assert offered == [["I am interested"]]  # nothing the Submit guard refuses is even offered
    second = run_on(browser_page, INTERESTED, tmp_path)
    assert (second["outcome"], second["reason"]) == ("ready", None) and len(offered) == 1


def test_a_form_that_comes_late_is_waited_for(browser_page, tmp_path):
    late = job("").replace("</script>", "setTimeout(open_, 4000);</script>")
    assert run_on(browser_page, late, tmp_path)["outcome"] == "ready"


def test_no_form_at_all_is_a_success_block_of_false(browser_page, tmp_path):
    end = run_on(browser_page, "<h1>Engineer</h1>", tmp_path)
    assert end["outcome"] == "failed" and not any(end["success"].values())
    assert "a place for a file" not in end["reason"]
