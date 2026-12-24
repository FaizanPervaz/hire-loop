"""The one list at the start: everything forms commonly ask that the CV does not say, nothing preset, nothing hidden."""

import pytest

from hireloop import fields
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.profile import MissingFact, Profile
from hireloop.types import Job, Meaning
from tests.test_app import app  # noqa: F401  (fixtures)

NEW = ("facts.cv_is_complete", "facts.sponsorship_elsewhere", "facts.how_i_use_ai", "facts.proud_of", "facts.looking_for",
       "consents.role_terms_ack")


def test_the_closing_statements_and_texts_are_fields():
    assert set(NEW) <= set(fields.by_path())


def needs(meaning, polarity, facts, work_status=None, country="DE"):
    profile = Profile.__new__(Profile)
    object.__setattr__(profile, "facts", facts)
    object.__setattr__(profile, "work_status", work_status or {})
    job = Job(url="", site_type="x", company="c", job_id="1", country=country, company_name="C", wording_name="")
    found = profile._work(Meaning(meaning, "JOB", "now_or_future", polarity), job)
    return None if isinstance(found, MissingFact) else found.canonical


def test_sponsorship_everywhere_not_listed_is_the_persons_own_statement():
    said = {"sponsorship_elsewhere": True}
    assert needs("needs_sponsorship", "positive", said) == "yes"
    assert needs("authorized_without_sponsorship", "positive", said) == "no"
    assert needs("needs_sponsorship", "positive", {}) is None
    assert needs("needs_sponsorship", "positive", said, country=None) is None
    assert needs("work_authorized", "positive", said) is None  # sponsorship needed does not say "may not work"
    listed = {"DE": {"authorized": True, "needs_sponsorship_now": False, "needs_sponsorship_future": False}}
    assert needs("needs_sponsorship", "positive", said, listed) == "no"  # what is listed wins


def select(page, label):
    return page.locator(".row").filter(has_text=label).first.locator("select")


def test_the_list_is_open_in_one_place_nothing_preset_and_one_click_takes_the_usual(app):
    app.put_profile({"facts.country_of_residence": "PK", "facts.first_name": "Robin"})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        ask = page.locator("section.ask")
        ask.wait_for()
        said = ask.inner_text()
        order = ["Allowed to work there now", "Companies where a relative", "Decline all voluntary",
                 "Tick plain privacy notices", "How you usually hear", "City", "Willing to move", "Salary you expect",
                 "Notice period", "LinkedIn", "How you use AI"]
        places = [said.find(label) for label in order]
        assert -1 not in places and places == sorted(places), dict(zip(order, places))
        assert all(value == "" for value in ask.locator("select:not(.money select)").evaluate_all(
            "all => all.map(s => s.value)")), "nothing is chosen for them"
        assert "before you have read it" in page.locator("main").inner_text()
        bar = page.locator("progress")
        before = int(bar.get_attribute("value"))
        page.get_by_role("button", name="None of these are true for me").click()
        page.get_by_role("button", name="Take the usual agreements").click()
        assert int(bar.get_attribute("value")) > before
        assert select(page, "Tick plain privacy notices").input_value() == "0"
        assert select(page, "Receive marketing").input_value() == "1"
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    kept = home.values(app.profile())
    assert kept["facts.noncompete"] is False and kept["facts.government_official"] is False
    assert kept["facts.relative_companies_complete"] is True and kept["facts.prior_employers_complete"] is True
    assert kept["consents.privacy_ack"] is True and kept["consents.role_terms_ack"] is True
    assert kept["consents.marketing_opt_in"] is False and "consents.truth_certification" not in kept
    assert "facts.cv_is_complete" not in kept and "facts.sponsorship_elsewhere" not in kept
