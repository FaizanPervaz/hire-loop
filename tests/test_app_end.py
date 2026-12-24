"""The end of a run: nothing is asked, and one box stands in one list (ini-51r.46 S1)."""

from hireloop.app import view
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (the fixture)


def step(kind, target, ok=True, method="rule", **detail):
    return {"event": "step", "kind": kind, "target": target, "method": method, "ok": ok,
            "detail": {"label": target, "occurrence": 0} | detail}


def card(*steps, outcome="needs_person"):
    lines = [{"event": "run_start", "job": {"url": "u"}, "agent": "learn"}, *steps,
             {"event": "run_end", "outcome": outcome, "reason": "x"}]
    return view.summary(lines)


def test_a_box_that_is_still_open_is_not_also_listed_as_filled():
    """qa1: "Current location: Karachi" stood as filled and as still needed."""
    said = card(step("fill", "location", actual="Karachi"),
                step("answer", "location", ok=False, required=True, why="no answer for required contact question"))
    assert said["filled"] == [] and [q["label"] for q in said["open"]] == ["location"]


def test_an_optional_box_with_nothing_is_listed_blank_and_a_filled_one_is_not():
    said = card(step("answer", "twitter", ok=False, required=False),
                step("answer", "name", required=True), step("fill", "name", actual="Robin"), outcome="ready")
    assert said["blank"] == ["twitter"] and [f["label"] for f in said["filled"]] == ["name"]


def test_the_headline_counts_the_list_it_stands_above(app):
    """E2E: "0 worked out" stood directly above "Worked out for you" with a text in it."""
    job = {"id": "j", "company": "Acme", "host": "a.test", "link": "https://a.test/1", "state": "ready", "now": "Ready",
           "site": "first", "rounds": 1, "tokens": 0, "tokens_known": True, "cost_usd": 0, "ai_calls": 0, "seconds": 1,
           "saving": None, "first_unfinished": False, "other_site": None, "notes": [], "more_pages": False,
           "contact": "none", "run_id": None, "needs": None, "blank": [], "open": [],
           "filled": [{"label": "Name", "value": "Robin", "check": False},
                      {"label": "Shift", "value": "Day", "check": True}],
           "written": [{"question": "w0", "label": "What excites you about us?", "text": "The bakery site.",
                        "options": [], "lines": ["Made a website"]}]}
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.wait_for_timeout(500)
        said = page.evaluate("job => { const card = {body: document.createElement('div'), form: document.createElement('div')};"
                             " draw(job, card); return card.body.innerText || card.body.textContent; }", job)
    assert "2 filled, 1 worked out, 0 empty" in said
    assert said.count("Worked out for you") == 1
