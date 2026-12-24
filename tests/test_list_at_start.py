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
        said = "\n".join(ask.locator(".row").all_inner_texts())  # the rows: the buttons above quote sentences too
        order = ["I am allowed to work in", "Companies where a relative", "Do not answer voluntary questions",
                 "agree to privacy notices", "How you usually hear", "City", "Willing to move", "Salary where you live",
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
        assert select(page, "agree to privacy notices").input_value() == "0"
        assert select(page, "send me advertising").input_value() == "1"
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    kept = home.values(app.profile())
    assert kept["facts.noncompete"] is False and kept["facts.government_official"] is False
    # the statements that close a list are not "none of these": only their own rows set them
    assert not {"facts.relative_companies_complete", "facts.prior_employers_complete"} & set(kept)
    assert kept["consents.privacy_ack"] is True and kept["consents.role_terms_ack"] is True
    assert kept["consents.marketing_opt_in"] is False and "consents.truth_certification" not in kept
    assert "facts.cv_is_complete" not in kept and "facts.sponsorship_elsewhere" not in kept


# arch L2 and super: a citizen may work there and needs no sponsorship, in that country only; their own word wins.
def status(facts, country, work_status=None, meaning="needs_sponsorship", polarity="positive"):
    return needs(meaning, polarity, facts, work_status, country)


PK = {"citizenship": ["PK"], "sponsorship_elsewhere": True}


def test_citizenship_proves_that_country_and_no_other():
    assert status(PK, "PK") == "no" and status(PK, "PK", meaning="work_authorized") == "yes"
    assert status(PK, "PK", meaning="authorized_without_sponsorship") == "yes"
    assert status(PK, "DE") == "yes" and status(PK, "DE", meaning="work_authorized") is None
    assert status({"citizenship": ["PK"]}, "DE") is None
    assert status({"citizenship": ["PK", "GB"]}, "GB") == "no"
    assert status(PK, None) is None


def test_what_the_person_said_for_that_country_wins():
    listed = {"PK": {"authorized": False, "needs_sponsorship_now": True, "needs_sponsorship_future": True}}
    assert status(PK, "PK", listed) == "yes"
    assert status(PK, "PK", listed, meaning="work_authorized") is None  # their "not now" says nothing of later: asked


@pytest.mark.parametrize("home_country, job", [("DE", "FR"), ("FR", "NL"), ("SE", "NO")])
def test_within_free_movement_neither_statement_decides(home_country, job):
    facts = {"citizenship": [home_country], "sponsorship_elsewhere": True}
    assert status(facts, job) is None and status(facts, job, meaning="work_authorized") is None
    assert status(facts, home_country) == "no"


def test_buttons_in_any_order_twice_and_after_typing_fill_only_what_is_empty(app):
    app.put_profile({"facts.first_name": "Robin", "facts.noncompete": True})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.locator("section.ask").wait_for()
        select(page, "I am a government official").select_option("0")  # typed before the press: Yes
        usual = page.get_by_role("button", name="Take the usual agreements")
        none = page.get_by_role("button", name="None of these are true for me")
        usual.click()
        none.click()
        page.get_by_text("5 answers set, 0 of yours kept").wait_for()
        page.get_by_text("2 answers set, 2 of yours kept").wait_for()
        assert select(page, "I am a government official").input_value() == "0"
        assert select(page, "(a non-compete)").input_value() == "0"
        page.get_by_role("button", name="Undo").first.click()  # the one beside "None of these"
        assert select(page, "I hold a security clearance").input_value() == ""
        assert select(page, "I am a government official").input_value() == "0"
        none.click()
        select(page, "I hold a security clearance").select_option("0")  # changed after the press
        none.click()
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    kept = home.values(app.profile())
    assert (kept["facts.noncompete"], kept["facts.government_official"], kept["facts.security_clearance"]) == (True,) * 3
    assert kept["consents.privacy_ack"] is True


def test_the_country_of_citizenship_is_shown_filled_and_saved_only_if_changed(app):
    app.put_profile({"facts.first_name": "Robin", "facts.citizenship": ["PK"]})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.get_by_text("because you are a citizen of Pakistan").first.wait_for()
        assert select(page, "I am allowed to work in Pakistan today").input_value() == "0"
        assert select(page, "to work in Pakistan now").input_value() == "1"
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    assert not [path for path in home.values(app.profile()) if path.startswith("work_status.PK")]
