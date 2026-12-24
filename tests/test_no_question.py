"""From the pasted link to the end nothing is asked (the operator's rule; C3 on ini-51r.46)."""

from hireloop import pages
from hireloop.app import jobs
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)

LINK = "https://jobs.example.test/acme/2"


class Done:
    def __init__(self, *args, **kwargs):
        pass

    def poll(self):
        return 0


def test_a_link_on_a_site_seen_before_starts_at_once(app, monkeypatch):
    """It used to stop on "Asked here before, and not in your details yet", at every link."""
    monkeypatch.setattr(jobs, "link_problem", lambda link, test_person: None)
    app.jobs.start = Done
    app.put_profile({"facts.first_name": "Robin"})
    pages.remember_questions(app.folder / "structures" / pages.portal_folder("jobs.example.test"),
                             [{"page": 0, "label": "Notice", "required": True, "options": [], "meaning": "notice_period"}])
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_placeholder("Paste job links, one per line").fill(LINK)
        page.get_by_role("button", name="Fill these applications").click()
        page.locator(".card").wait_for(timeout=5000)
        assert page.locator("main input:visible, main select:visible, main textarea:visible").count() == 1  # the links box
    assert len(app.jobs.items) == 1


def card(app, state):
    job = {"id": "1", "state": state, "company": "Acme", "host": "jobs.example.test", "link": LINK, "now": "x",
           "tokens": 0, "tokens_known": True, "cost_usd": 0, "ai_calls": 0, "seconds": 1, "rounds": 1, "saving": None,
           "contact": "typed", "needs": None, "other_site": None, "notes": [], "more_pages": False, "run_id": None,
           "site": None, "first_unfinished": False, "events": [], "blank": [], "written": [],
           "filled": [{"label": "Name", "value": "Robin", "check": False, "question": "c0", "options": []}],
           "open": [{"question": "q0", "label": "Notice period", "options": [], "keeps": "profile", "why": "no answer",
                     "hint": "", "company_known": True}]}
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.wait_for_timeout(500)
        return page.evaluate("""job => { const card = {body: document.createElement('div'), form: document.createElement('div')};
            draw(job, card); return {text: card.body.textContent, inputs: card.body.querySelectorAll('input, select, textarea').length,
            links: [...card.body.querySelectorAll('a')].map(a => a.textContent)}; }""", job)


def test_no_screen_before_the_end_holds_an_input(app):
    for state in ("waiting", "working", "needs_you"):
        assert card(app, state)["inputs"] == 0, state


def test_at_the_end_one_quiet_line_leads_to_the_details(app):
    seen = card(app, "open")
    assert "You could fill these for next time: Notice period" in seen["text"] and "Your details" in seen["links"]
