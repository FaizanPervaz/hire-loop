"""A site seen before: what the profile lacks is asked together, before filling."""

from hireloop import pages
from hireloop.app import jobs
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)

LINK = "https://jobs.example.test/acme/2"


def seen(app, *rows):
    pages.remember_questions(app.folder / "structures" / pages.portal_folder("jobs.example.test"),
                             [{"page": n, "label": f"q{n}", "required": required, "options": [], "meaning": meaning}
                              for n, (meaning, required) in enumerate(rows)])


def test_only_the_profiles_own_missing_fields_that_were_required_are_asked(app):
    app.put_profile({"facts.first_name": "Robin"})
    seen(app, ("first_name", True), ("notice_period", True), ("city", False), ("why_company", True),
         ("privacy_ack", True), ("gender", True), ("work_authorized", True), ("unknown", True),
         ("linkedin", True))
    assert [f["path"] for f in app.ahead([LINK])["fields"]] == ["facts.linkedin", "facts.notice_period"]
    assert app.ahead(["https://never.seen.test/1"]) == {"fields": []}


def test_the_screen_asks_before_the_job_starts(app, monkeypatch):
    monkeypatch.setattr(jobs, "link_problem", lambda link, test_person: None)

    class Done:
        def __init__(self, *args, **kwargs):
            pass

        def poll(self):
            return 0

    app.jobs.start = Done
    app.put_profile({"facts.first_name": "Robin"})
    seen(app, ("notice_period", True))
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_placeholder("Paste job links, one per line").fill(LINK)
        page.get_by_role("button", name="Fill these applications").click()
        page.get_by_text("Asked here before, and not in your details yet").wait_for()
        assert app.jobs.items == []
        page.locator(".row input[type=text]").fill("Two weeks")
        page.get_by_role("button", name="Save and fill").click()
        page.locator(".card").wait_for()
    assert app.profile()["facts"]["notice_period"] == "Two weeks" and len(app.jobs.items) == 1
