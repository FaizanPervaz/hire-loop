"""A company nobody named is never taken for one (ini-51r.43): not from the address, not in a statement about employers."""

import json

import pytest

from hireloop import agent
from hireloop.app import home, server
from hireloop.browser import open_page

FORM = ('<title>Join us</title><form><label for="first_name">First name*</label><input id="first_name" required>'
        "<fieldset><legend>{question} *</legend>"
        '<label><input type="radio" name="q" value="y" required>Yes</label>'
        '<label><input type="radio" name="q" value="n" required>No</label></fieldset>'
        "<button>Hand in</button></form>")
NAMED = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Join us",'
         '"hiringOrganization":{"@type":"Organization","name":"Acme Robotics"}}</script>')


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def reads_the_question(**kwargs):
    """The AI, scripted: it reads the one question right, as one about working for this employer in the past."""
    sent = json.loads(kwargs["prompt"])
    if isinstance(sent, list):  # the compact call: [question, choices]
        return {"a": [choices.index("prior employment") + 1 if "prior employment" in choices else 0
                      for _, choices in sent]}
    return {"answers": [{"n": q["n"], "meaning": {"meaning": "prior_employment", "country": None, "when": "past",
                                                  "polarity": "positive", "employer": "this"},
                         "options": {"Yes": "yes", "No": "no"}} for q in sent["questions"]]}


@pytest.fixture(autouse=True)
def scripted_ai(monkeypatch):
    monkeypatch.setattr(agent.ai, "ask", reads_the_question)


def ticked(page, tmp_path, url, body, **facts):
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                   "answer_book": {}, "facts": {"first_name": "Robin"} | facts}), encoding="utf-8")
    page.unroute_all()
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    end = agent.run(page, url, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", profile_path=profile)
    chosen = page.locator("input[name=q]:checked")
    return end, chosen.get_attribute("value") if chosen.count() else None


@pytest.mark.parametrize("url", ["https://acme.portal-one.test/jobs/1", "https://portal-two.test/apply/1",
                                 "https://careers.acme.test/job/1"])
@pytest.mark.parametrize("question", ["Have you ever worked for us before?",
                                      "Have you previously been employed by this company?"])
def test_no_statement_about_a_former_employer_on_a_page_that_names_none(page, tmp_path, url, question):
    """The person did work there; the page just does not say who it is."""
    end, answer = ticked(page, tmp_path, url, FORM.format(question=question),
                         prior_employers=["Acme Robotics"], prior_employers_complete=True)
    assert answer is None and end["outcome"] != "ready"


@pytest.mark.parametrize("employers,expected", [(["Acme Robotics"], "y"), (["Foo"], "n")])
def test_an_employer_the_page_names_is_looked_up(page, tmp_path, employers, expected):
    _, answer = ticked(page, tmp_path, "https://acme.portal-one.test/jobs/1",
                       NAMED + FORM.format(question="Have you ever worked for us before?"),
                       prior_employers=employers, prior_employers_complete=True)
    assert answer == expected


@pytest.mark.parametrize("piece", ["jobs", "apply", "job"])
def test_a_piece_of_the_address_never_becomes_a_former_employer(tmp_path, piece):
    folder = home.resolve(str(tmp_path / "home"))
    home.save_profile(folder, home.new_profile(True) | {"facts": {"prior_employers": ["Foo"]}})
    app = server.App(folder, True)
    question = {"path": "facts.prior_employers", "polarity": "positive"}
    app._keep_in_profile(question, "Yes", {"job": {"company": piece, "company_name": piece}})
    assert home.load_profile(folder)["facts"]["prior_employers"] == ["Foo"]


# an answer written for one company, saved as a fact about the person

@pytest.mark.parametrize("label", ["Why do you want to work at Alpha Bank?", "Why Alpha Bank?",
                                   "How did you hear about us?"])
def test_an_answer_about_one_company_typed_on_its_form_never_goes_to_the_profile(label):
    from hireloop import meanings
    from hireloop.app import view
    from hireloop.text import normalise
    from hireloop.types import Field

    key = normalise(label, "Alpha Bank")
    [meaning] = meanings.propose(Field(key=key, label=label, control="text", required=True), "Alpha Bank")
    assert view.keeps(label, key, (meaning.meaning, "rule", None, meaning.polarity))[0] != "profile"


# the job posting data of another job on the page

LEGAL = "Are you legally authorized to work in the country where this job is located?"
WORK = {"US": {"authorized": True, "needs_sponsorship_now": False, "needs_sponsorship_future": False}}


def posting(title, url, company):
    data = {"@context": "https://schema.org", "@type": "JobPosting", "title": title, "url": url,
            "hiringOrganization": {"@type": "Organization", "name": company},
            "jobLocation": {"@type": "Place", "address": {"addressCountry": "US", "addressLocality": "Austin"}}}
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


@pytest.mark.parametrize("title,url,company,expected", [
    ("Join us", "https://jobs.example.test/acme/jobs/1", "Acme", "y"),
    ("Barista", "https://other.test/jobs/99", "Coffee Corp", None)])
def test_only_the_posting_of_this_very_job_says_where_the_job_is(page, tmp_path, title, url, company, expected):
    """One posting on the page is not proof that it is this job's: it may be a "similar job"."""
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": WORK, "consents": {},
                                   "answer_book": {}, "facts": {"first_name": "Robin"}}), encoding="utf-8")
    body = posting(title, url, company) + FORM.format(question=LEGAL)
    page.unroute_all()
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    agent.run(page, "https://jobs.example.test/acme/jobs/1", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
              profile_path=profile, no_ai=True)
    chosen = page.locator("input[name=q]:checked")
    assert (chosen.get_attribute("value") if chosen.count() else None) == expected
