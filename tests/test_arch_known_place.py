"""arch: a job whose place is known, but not in the US, is a known place for the salary too."""
import json
import pytest
from hireloop import agent
from hireloop.app import home
from hireloop.browser import open_page

L = lambda lo, hi, c: {"min": lo, "max": hi, "currency": c, "period": "year"}
FORM = ('<form><label for="first_name">First Name*</label><input id="first_name" required>'
        '<label for="t">Salary expectation*</label><input id="t" type="text" required>'
        '<label for="n">Expected annual salary*</label><input id="n" type="number" required><button>Submit application</button></form>')


@pytest.mark.parametrize("place, text, number", [
    ({"addressLocality": "Lahore", "addressCountry": "PK"}, "3,000,000 to 4,200,000 PKR per year", "3000000"),
    ({"addressLocality": "Berlin", "addressCountry": "DE"}, "60,000 to 72,000 USD per year", ""),
    ({"addressLocality": "New York", "addressCountry": "US"}, "60,000 to 72,000 USD per year", "60000"),
    ({"addressLocality": "Karachi", "addressCountry": "PK"}, "3,000,000 to 4,200,000 PKR per year", "3000000"),
    ({"addressLocality": "London", "addressCountry": "GB"}, "60,000 to 72,000 USD per year", ""),
    ({"addressLocality": "Dubai", "addressCountry": "AE"}, "60,000 to 72,000 USD per year", ""),
])
def test_the_salary_goes_by_the_jobs_place(tmp_path, monkeypatch, place, text, number):
    folder = home.resolve(str(tmp_path / "home"))
    home.save_profile(folder, home.apply(home.new_profile(True), {
        "facts.first_name": "Robin", "facts.country_of_residence": "PK", "facts.salary_expectation": L(3000000, 4200000, "PKR"),
        "facts.salary_abroad": L(60000, 72000, "USD"), "facts.salary_single": "lower"}))
    monkeypatch.setattr(agent.ai, "ask", lambda **k: {"answers": [{"n": q["n"], "options": {}, "meaning": {
        "meaning": "salary_expectation", "country": None, "when": None, "polarity": None, "employer": None}}
        for q in json.loads(k["prompt"])["questions"]]} if k["purpose"] == "understand" and "questions" in k["prompt"] else {"drafts": []})
    rec = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Engineer", "hiringOrganization": {"@type": "Organization", "name": "Acme"},
           "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress"} | place}}
    html = f'<script type="application/ld+json">{json.dumps(rec)}</script><title>Engineer at Acme</title><h1>Engineer</h1>' + FORM
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/jobs/1", cache_dir=folder / "cache", runs_dir=folder / "runs", profile_path=folder / "profile.json", private=True)
        got = (page.input_value("#t"), page.input_value("#n"))
    assert got == (text, number), end["reason"]
