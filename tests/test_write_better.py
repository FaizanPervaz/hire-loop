""""Write this one better": a picked text is written the long way once, on the press only (ini-51r.37, arch's D)."""

import json

import pytest

from hireloop import drafts
from hireloop.app import server, view
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)

ASKED = {"q": 0, "question": "Why do you want to work here?", "required": True, "limit": None, "options": [],
         "short": False, "about_company": True}


def picked(app, monkeypatch, entry=None):
    """A run that ended with one picked box."""
    run = app.folder / "runs" / "r1"
    run.mkdir(parents=True)
    (run / "drafts.json").write_text(json.dumps({"w|0": entry or {
        "text": "I built a site.", "lines": [], "better": {"asked": ASKED, "job": {"company": "Acme", "text": "We build."}}}}),
        encoding="utf-8")
    app.put_profile({"facts.first_name": "Robin"})
    written = [{"question": "w0", "key": "w", "at": "w|0", "label": "Why do you want to work here?", "picked": True}]
    monkeypatch.setattr(app, "job", lambda ident: {"id": ident, "run_id": "r1"})
    monkeypatch.setattr(app, "show", lambda job, after=-1: {"written": written})


def test_one_press_writes_that_box_the_long_way_and_says_what_it_cost(app, monkeypatch):
    seen = []

    def write(lines, job, asked, log, details, failed=None, close=None):
        seen.append((job["company"], asked, bool(log.private)))
        log.write("ai_call", purpose="essay", input_tokens=3000, cache_read_tokens=0, cache_write_tokens=0,
                  output_tokens=500, tokens_known=True, ok=True)
        return {0: {"text": "I built the booking site at Northwind.", "lines": ["Built the booking site"]}}

    monkeypatch.setattr(drafts, "write", write)
    picked(app, monkeypatch)
    got = app.better("1", "w0")
    assert got == {"text": "I built the booking site at Northwind.", "lines": ["Built the booking site"], "tokens": 3500,
                   "failed": False}
    assert seen == [("Acme", [ASKED], True)]  # with the guard against the person's name in a prompt
    assert list((app.folder / "better-runs").glob("*.jsonl"))


def test_a_box_that_was_not_picked_cannot_be_asked_for_and_nothing_better_leaves_the_text(app, monkeypatch):
    calls = []
    monkeypatch.setattr(drafts, "write", lambda *a, **k: calls.append(1) or {})
    picked(app, monkeypatch, {"text": "Written the long way already.", "lines": []})
    with pytest.raises(server.Problem):
        app.better("1", "w0")
    with pytest.raises(server.Problem):
        app.better("1", "w7")
    assert calls == []


def test_the_card_offers_it_with_its_price_only_for_a_picked_text(app):
    job = {"id": "1", "state": "open", "company": "Acme", "host": "h", "link": "l", "now": "x", "tokens": 0,
           "tokens_known": True, "cost_usd": 0, "ai_calls": 0, "seconds": 1, "rounds": 1, "saving": None, "contact": "typed",
           "needs": None, "other_site": None, "notes": [], "more_pages": False, "run_id": None, "site": None,
           "first_unfinished": False, "events": [], "blank": [], "filled": [], "open": [],
           "written": [{"question": "w0", "label": "Why?", "text": "Short.", "lines": [], "options": [], "picked": True},
                       {"question": "w1", "label": "Tell us more", "text": "Long.", "lines": [], "options": []}]}
    with open_page() as page:
        page.route("**/api/jobs/1/better", lambda route: route.fulfill(
            content_type="application/json", body='{"text": "A better one.", "lines": [], "tokens": 3500}'))
        page.goto(f"{app.url}/#{app.token}")
        page.wait_for_timeout(500)
        page.evaluate("job => { const card = {body: document.createElement('div'), form: document.createElement('div')};"
                      "draw(job, card); document.querySelector('main').replaceChildren(card.body); }", job)
        buttons = page.get_by_role("button", name="Write this one better (about 4,000 tokens)")
        assert buttons.count() == 1
        buttons.click()
        page.get_by_text("Written again for 3,500 tokens").wait_for()
        assert page.locator("main textarea").nth(0).input_value() == "A better one."


JOB_ON_CARD = {"id": "1", "state": "open", "company": "Acme", "host": "h", "link": "l", "now": "x", "tokens": 0,
               "tokens_known": True, "cost_usd": 0, "ai_calls": 0, "seconds": 1, "rounds": 1, "saving": None,
               "contact": "typed", "needs": None, "other_site": None, "notes": [], "more_pages": False, "run_id": None,
               "site": None, "first_unfinished": False, "events": [], "blank": [], "filled": [], "open": [],
               "written": [{"question": "w0", "label": "Why?", "text": "Short.", "lines": [], "options": [], "picked": True}]}
BUTTON = "Write this one better (about 4,000 tokens)"


def card(page, app, answer):
    page.route("**/api/jobs/1/better", lambda route: route.fulfill(content_type="application/json", body=json.dumps(answer)))
    page.goto(f"{app.url}/#{app.token}")
    page.wait_for_timeout(500)
    page.evaluate("job => { const card = {body: document.createElement('div'), form: document.createElement('div')};"
                  "draw(job, card); document.querySelector('main').replaceChildren(card.body); }", JOB_ON_CARD)


def test_what_the_person_typed_in_the_box_is_never_overwritten(app):
    """arch B1: typed before the press, or during the two minutes of waiting, their words were gone."""
    with open_page() as page:
        card(page, app, {"text": "A better one.", "lines": [], "tokens": 3500, "failed": False})
        box = page.locator("main textarea").nth(0)
        box.fill("My own words.")
        page.get_by_role("button", name=BUTTON).click()
        page.get_by_text("Written again for 3,500 tokens").wait_for()
        assert box.input_value() == "My own words." and page.get_by_text("A better one.").is_visible()
        page.get_by_role("button", name="Take this one").click()
        assert box.input_value() == "A better one."


def test_an_ai_that_does_not_answer_is_said_and_the_button_stays(app, monkeypatch):
    """arch B2: the card said nothing better could be written, which nobody had tried."""
    def write(lines, job, asked, log, details, failed=None, close=None):
        failed.append("call")
        return {}

    monkeypatch.setattr(drafts, "write", write)
    picked(app, monkeypatch)
    assert app.better("1", "w0") == {"text": None, "lines": [], "tokens": 0, "failed": True}
    with open_page() as page:
        card(page, app, {"text": None, "lines": [], "tokens": 0, "failed": True})
        page.get_by_role("button", name=BUTTON).click()
        page.get_by_text("The AI did not answer. Try again.").wait_for()
        assert page.get_by_role("button", name=BUTTON).is_enabled()
        assert not page.get_by_text("Nothing better could be written").count()
