"""At most 12 questions on the open screen; nothing about law or consent is filled in (the operator, ini-51r.46)."""

import json
import re

from hireloop import profile as profiles
from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)

CV = {"facts.first_name": "Robin", "facts.last_name": "Example", "facts.email": "robin@example.com",
      "facts.phone": "+1 415 555 0132", "facts.city": "Lahore", "facts.country_of_residence": "PK",
      "facts.school": "Example University", "facts.prior_employers": ["Northwind"]}
LAW = ("work_status.", "consents.", "facts.cv_is_complete", "facts.noncompete", "facts.government",
       "facts.at_least_18", "facts.sponsorship_elsewhere", "facts.citizenship", "facts.relative",
       "facts.prior_employers_complete")


def read_cv(app):
    app.cv = app.cv | {"state": "done", "found": [{"path": k, "value": v, "quote": "q"} for k, v in CV.items()]}


def details(page, app):
    page.goto(f"{app.url}/#{app.token}")
    page.get_by_role("button", name=re.compile("Your details")).click()
    page.locator("section.ask").wait_for()


def save(page):
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_placeholder("Paste job links, one per line").wait_for()


def test_a_new_person_sees_twelve_questions_and_nothing_of_law_or_consent_is_saved_without_a_press(app):
    read_cv(app)
    with open_page() as page:
        details(page, app)
        assert page.locator("section.ask .q").count() == 12
        page.get_by_text("1 of 12 answered").wait_for()  # how you hear about jobs: preset, changeable
        assert page.locator("details[open]").count() == 0
        assert page.get_by_role("heading", name="From your CV, please check").count() == 1
        save(page)
    kept = home.values(app.profile())
    assert not [p for p in kept if p.startswith(LAW)], kept
    assert kept["facts.how_heard"] == ["Company website"] and kept["facts.decline_voluntary"] is True
    assert kept["facts.first_name"] == "Robin"


def test_a_press_without_touching_changes_no_old_answer(app):
    """Save used to send "nothing" for a box that reads empty: an unticked box would have erased an old answer."""
    old = {"facts.first_name": "Robin", "facts.noncompete": True, "facts.government_official": True,
           "facts.at_least_18": False, "consents.privacy_ack": False, "work_status.US.authorized": False,
           "work_status.US.needs_sponsorship_now": True, "facts.decline_voluntary": False,
           "facts.how_heard": ["A friend"], "facts.cv_is_complete": False, "facts.relative_companies": ["Acme"]}
    app.put_profile(old)
    before = home.values(app.profile())
    with open_page() as page:
        details(page, app)
        save(page)
    assert home.values(app.profile()) == before


def test_row_11_ticked_says_so_and_unticked_is_not_answered(app):
    with open_page() as page:
        details(page, app)
        page.get_by_label("I am 18 or older.").check()
        page.get_by_label(re.compile("no non-compete")).check()
        page.get_by_label(re.compile("no non-compete")).uncheck()
        save(page)
    kept = home.values(app.profile())
    assert kept["facts.at_least_18"] is True
    assert "facts.noncompete" not in kept and "facts.government_official" not in kept


def test_row_2_one_country_without_visa_help_and_a_permit_that_runs_out(app):
    with open_page() as page:
        details(page, app)
        q = page.locator('.q[data-q="visa"]')
        for country in ("Pakistan", "Germany"):
            q.get_by_placeholder("Country").fill(country)
            q.get_by_role("button", name="Add").click()
            q.get_by_text(country).first.wait_for()
        q.locator(".country", has_text="Germany").get_by_label("permit that runs out").check()
        q.get_by_label(re.compile("Everywhere else")).check()
        save(page)
    kept = home.values(app.profile())
    assert (kept["work_status.PK.authorized"], kept["work_status.PK.needs_sponsorship_now"],
            kept["work_status.PK.needs_sponsorship_future"]) == (True, False, False)
    assert kept["work_status.DE.needs_sponsorship_future"] is True and kept["facts.sponsorship_elsewhere"] is True
    with open_page() as page:  # seen again, and one taken off
        details(page, app)
        page.locator('.q[data-q="visa"] .country', has_text="Germany").get_by_role("button", name="Remove").click()
        save(page)
    kept = home.values(app.profile())
    assert not [p for p in kept if p.startswith("work_status.DE")] and kept["work_status.PK.authorized"] is True


def test_an_old_answer_that_says_help_is_needed_is_said_and_not_overwritten(app):
    app.put_profile({"work_status.US.authorized": False, "work_status.US.needs_sponsorship_now": True})
    with open_page() as page:
        details(page, app)
        q = page.locator('.q[data-q="visa"]')
        q.get_by_placeholder("Country").fill("US")
        q.get_by_role("button", name="Add").click()
        q.get_by_text("You answered before that you need help there").wait_for()
        save(page)
    assert home.values(app.profile())["work_status.US.needs_sponsorship_now"] is True


def test_what_follows_by_code_and_what_is_junk(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    home.save_profile(folder, home.apply(home.new_profile(True), {
        "facts.first_name": "Robin", "facts.work_modes": ["Hybrid"], "facts.proud_of": "xx",
        "facts.looking_for": "test test test test test", "facts.how_i_use_ai": "To read long logs and draft tests."}))
    facts = profiles.load(folder / "profile.json").facts
    assert facts["preferred_name"] == "Robin" and facts["willing_onsite"] is True
    assert "proud_of" not in facts and "looking_for" not in facts and facts["how_i_use_ai"].startswith("To read")


def test_the_same_salary_press_disturbs_no_other_answer(app):
    old = {"facts.salary_expectation": {"min": 100, "max": 200, "currency": "USD", "period": "year"},
           "facts.first_name": "Robin", "facts.cv_is_complete": True, "facts.how_heard": ["A friend"],
           "consents.privacy_ack": True}
    app.put_profile(old)
    before = home.values(app.profile())
    with open_page() as page:
        details(page, app)
        page.get_by_role("button", name="The same as where I live").click()
        save(page)
    after = home.values(app.profile())
    assert after["facts.salary_abroad"]["min"] == 100 and after["facts.salary_abroad"]["currency"] == "USD"
    assert {k: v for k, v in after.items() if k in before} == before, after
