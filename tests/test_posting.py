"""Job data from schema.org, cookie banners, phone readback and relocation (ini-51r.14)."""

import json
from types import SimpleNamespace

import pytest

from hireloop import agent, cookies, posting
from hireloop.controls import Controls
from hireloop.types import Answer, Field, Job, Locator, Meaning
from tests.test_agent import page, serve  # noqa: F401  (fixtures)

URL = "https://jobs.example.test/acme/42"


def job_posting(title="Engineer", url=None, locations=("Austin",), country="US", **more):
    data = {"@type": "JobPosting", "title": title, "hiringOrganization": {"name": "Acme Inc"},
            "jobLocation": [{"address": {"addressLocality": x, "addressCountry": country}} for x in locations]}
    return data | ({"url": url} if url else {}) | more


def picked(*postings, title="Engineer @ Acme"):
    return posting.pick({"ld": [json.dumps(p) for p in postings]}, URL, title)


@pytest.mark.parametrize("found, country", [
    (job_posting(), "US"),
    (job_posting(locations=("Austin", "Boston")), "US"),
    (job_posting(locations=("London",), country="GB"), None),
    (job_posting(locations=("Austin",), applicantLocationRequirements={"@type": "Country", "name": "Canada"}), None),
    (job_posting(locations=(), jobLocationType="TELECOMMUTE",
                 applicantLocationRequirements=[{"@type": "Country", "name": "USA"}]), "US"),
])
def test_the_places_of_a_posting_give_the_country(found, country):
    data = picked(found)
    assert data["company"] == "Acme Inc" and agent.posted_country(data["places"]) == country


def test_broken_data_another_job_and_two_postings():
    assert posting.pick({"ld": ["{not json"]}, URL, "x") is None
    assert posting.pick({"ld": ["{", json.dumps({"@graph": [job_posting()]})]}, URL, "Engineer")["title"] == "Engineer"
    assert posting.pick({"ld": [json.dumps(job_posting())]}, URL, "x") is None  # the only one proves nothing
    other = job_posting("Designer", "https://jobs.example.test/acme/7", ("London",), "GB")
    mine = job_posting("Engineer", URL)
    assert picked(other, mine)["title"] == "Engineer"
    assert picked(other, job_posting("Writer", "https://jobs.example.test/acme/8")) is None
    assert picked(job_posting(locations=("Austin",)), job_posting(locations=("Boston",))) is None
    assert len(picked(job_posting(title="x" * 500, url=URL))["title"]) == posting.LIMIT


def test_microdata_is_read_from_a_page(page):
    serve(page, """<title>Engineer - Acme</title><div itemscope itemtype="https://schema.org/JobPosting">
      <h1 itemprop="title">Engineer</h1>
      <span itemprop="hiringOrganization" itemscope><b itemprop="name">Acme</b></span>
      <span itemprop="jobLocation" itemscope><span itemprop="address" itemscope>
        <i itemprop="addressLocality">Austin</i><i itemprop="addressCountry">US</i></span></span></div>""")
    page.goto(URL)
    data = posting.read(page.main_frame)
    assert data["company"] == "Acme" and agent.posted_country(data["places"]) == "US"


def banner(*buttons):
    inner = "".join(f'<button onclick="window.clicked=this.textContent">{b}</button>' for b in buttons)
    return f'<div class="cookie-banner">We use cookies.{inner}</div>'


@pytest.mark.parametrize("buttons, result, clicked", [
    (("Accept all", "Reject all"), "declined", "Reject all"),
    (("Accept", "Only necessary cookies"), "declined", "Only necessary cookies"),
    (("Accept all", "Close"), "closed", "Close"),
    (("Accept all", "OK", "Settings"), "left", None),
])
def test_a_cookie_banner_is_never_accepted(page, buttons, result, clicked):
    serve(page, banner(*buttons))
    page.goto(URL)
    assert cookies.dismiss(page, Controls(page)) == result
    assert page.evaluate("window.clicked || null") == clicked


def test_an_application_consent_block_is_not_a_cookie_banner(page):
    serve(page, '<div class="consent">We keep your data.<input type="text"><button>Decline</button></div>')
    page.goto(URL)
    assert cookies.dismiss(page, Controls(page)) is None


@pytest.mark.parametrize("shown, ok", [
    ("415-555-0132", True), ("+14155550132", True), ("(415) 555-0132", True),
    ("555-0132", False), ("415-555-0199", False), ("", False),
])
def test_a_phone_is_compared_by_digits(shown, ok):
    run = SimpleNamespace(controls=SimpleNamespace(read=lambda *a: shown), spec=lambda f: [], frame=None)
    field = Field(key="mobile", label="Mobile", control="text", locators=(Locator("id", "x"),))
    answer = Answer("+1 415 555 0132", "+1 415 555 0132")
    assert agent.Run.read_back(run, field, answer, None, answer.text)[0] is ok


@pytest.mark.parametrize("label, named, job, answered", [
    ("Are you willing to relocate?", None, "US", True),
    ("Are you willing to relocate?", None, None, False),
    ("Are you open to relocating to Stockholm?", None, "US", False),
    ("Are you willing to relocate to San Francisco, CA?", None, "US", True),
    ("Are you Open to Relocate to Mumbai?", None, "US", False),
    ("Are you willing to relocate?", "SE", "US", False),
])
def test_relocation_is_answered_only_where_work_status_is_on_file(label, named, job, answered):
    run = SimpleNamespace(profile=SimpleNamespace(work_status={"US": {}}))
    found = agent.Run.may_relocate(run, Job("u", "greenhouse", "acme", "1", job), label,
                                   Meaning("willing_to_relocate", named, None, "positive"))
    assert found is answered
