"""Greenhouse's own record of the job as one more voice for the company's name (ini-51r.43, arch G1-G5)."""

import json
from pathlib import Path

import pytest

from hireloop import agent, posting
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
URL = "https://boards.greenhouse.io/embed/job_app?for=block&token=42"
ASK = "Have you previously been employed at {}?"


class Reply:
    def __init__(self, data, ok=True):
        self.data, self.ok = data, ok

    def json(self):
        return self.data


def asked_for(data, ok=True):
    page = type("P", (), {})()
    page.request = type("R", (), {"get": staticmethod(lambda url, timeout: Reply(data, ok))})()
    return agent.listed_job(page, agent.job_of(URL))[2]


@pytest.mark.parametrize("data,ok,name", [
    ({"id": 42, "company_name": "Block"}, True, "Block"),
    ({"id": 43, "company_name": "Block"}, True, ""),
    ({"company_name": "Block"}, True, ""),
    ({"id": 42, "company_name": ""}, True, ""),
    ({"id": 42}, True, ""),
    ({"id": 42, "company_name": "Block"}, False, ""),
])
def test_the_record_names_the_company_only_for_this_very_job(data, ok, name):
    assert asked_for(data, ok) == name


@pytest.mark.parametrize("said,name", [
    (("Block", None, None), "Block"), ((None, None, "Block"), "Block"), (("Block, Inc.", None, "Block"), "Block, Inc."),
    (("Square", None, "Block"), ""), ((None, "Square", "Block"), ""), ((None, None, "Confidential"), ""),
    ((None, None, ""), ""),
])
def test_everything_that_says_something_must_agree(said, name):
    assert agent.stated_name(*said) == name


def run(tmp_path, monkeypatch, question, record, **facts):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= facts
    person = tmp_path / "person.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(agent, "listed_job", lambda page, job: ("", "", record))
    body = (f'<title>Join</title><form><fieldset><legend>{question} *</legend>'
            '<label><input type="radio" name="q" value="y" required>Yes</label>'
            '<label><input type="radio" name="q" value="n" required>No</label></fieldset>'
            '<button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        agent.run(page, URL, cache_dir=tmp_path / "c", runs_dir=tmp_path / "r", profile_path=person)
        chosen = page.locator("input[name=q]:checked")
        return chosen.get_attribute("value") if chosen.count() else None


@pytest.fixture(autouse=True)
def reads_prior_employment(monkeypatch):
    reading = {"meaning": "prior_employment", "country": None, "when": "past", "polarity": "positive",
               "employer": "this"}

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        return {"answers": [{"n": q["n"], "meaning": reading, "options": {"Yes": "yes", "No": "no"}}
                            for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)


@pytest.mark.parametrize("employers,complete,chosen", [
    (["Block"], True, "y"), (["Foo"], True, "n"), (["Foo"], False, None),
])
def test_a_former_employee_is_yes_and_another_is_no_only_with_a_complete_list(tmp_path, monkeypatch, employers,
                                                                            complete, chosen):
    facts = {"prior_employers": employers, "prior_employers_complete": complete}
    assert run(tmp_path, monkeypatch, ASK.format("Block"), "Block", **facts) == chosen


@pytest.mark.parametrize("question", [ASK.format("Cash App"), "Have you worked at Cash App in the US?"])
def test_a_question_naming_another_company_than_the_record_stays_open(tmp_path, monkeypatch, question):
    facts = {"prior_employers": ["Block"], "prior_employers_complete": True}
    assert run(tmp_path, monkeypatch, question, "Block", **facts) is None


def test_with_no_record_the_person_is_asked(tmp_path, monkeypatch):
    facts = {"prior_employers": ["Block"], "prior_employers_complete": True}
    assert run(tmp_path, monkeypatch, ASK.format("Block"), "", **facts) is None


@pytest.mark.parametrize("opened,job_page", [
    ("https://jobs.lever.co/zoox/abc/apply", "https://jobs.lever.co/zoox/abc"),
    ("https://jobs.ashbyhq.com/x/abc/application?utm=1", "https://jobs.ashbyhq.com/x/abc"),
    ("https://x.teamtailor.com/jobs/1-eng/applications/new", "https://x.teamtailor.com/jobs/1-eng"),
    ("https://apply.workable.com/acme/j/9/apply/", "https://apply.workable.com/acme/j/9"),
    ("https://a.test/jobs/1", ""), ("https://boards.greenhouse.io/embed/job_app?for=a&token=1", ""),
    ("https://a.test/apply", ""),
])
def test_the_job_page_is_the_opened_path_without_its_apply_part(opened, job_page):
    assert posting.job_page(opened) == job_page


def html_of(title="Engineer", company="Zoox", head="<h2>Engineer</h2>", postings=1):
    data = {"@type": "JobPosting", "title": title, "hiringOrganization": {"name": company}}
    script = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    return f"<title>Careers</title>{head}{script * postings}"


@pytest.mark.parametrize("body,form_titles,company", [
    (html_of(), ["Engineer"], "Zoox"), (html_of(), [], "Zoox"),
    (html_of(), ["Designer"], None),  # the form shows another job's title
    (html_of(head="<h2>Designer</h2>"), ["Engineer"], None),  # not this job's title
    (html_of(head="<h1>Engineer</h1>"), ["Engineer"], "Zoox"),
    ("<title>x</title>", ["Engineer"], None),
])
def test_the_job_pages_posting_counts_only_for_this_very_job(body, form_titles, company):
    found = posting.from_html(body, "https://jobs.lever.co/zoox/abc", form_titles)
    assert (found or {}).get("company") == company


class Page:
    """A form page with no posting; the job page one step up states the company."""

    def __init__(self, body):
        self.asked = []
        self.body = body

    def get(self, url, timeout):
        self.asked.append(url)
        return type("R", (), {"ok": True, "text": lambda inner: self.body})()


def test_the_job_page_is_asked_once_and_only_when_no_name_is_known(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(agent, "job_page_posting", lambda page, url, titles: fetched.append(url) or
                        {"company": "Block", "places": [], "title": "Join"})
    facts = {"prior_employers": ["Block"], "prior_employers_complete": True}
    assert run(tmp_path, monkeypatch, ASK.format("Block"), "", **facts) == "y" and len(fetched) == 1
    assert run(tmp_path, monkeypatch, ASK.format("Block"), "Block", **facts) == "y" and len(fetched) == 1


@pytest.mark.parametrize("question,open_", [
    ("Who referred you?", False), ("Were you referred by a current employee?", False),
    ("Were you referred by someone at Cash App?", True), ("Were you referred by someone at Block?", False),
])
def test_a_referral_question_naming_no_company_is_this_ones(question, open_):
    meaning = agent.Meaning("referred", polarity="positive")
    assert agent.Run.names_another_company(meaning, question, "Block, Inc.") is open_


def test_the_key_is_the_same_whichever_voice_spelled_the_name():
    one = agent.answer_key("https://a.test/1", "Acme Inc", None, "Acme")
    assert one == agent.answer_key("https://a.test/1", None, None, "Acme") == "a.test|acme"


def test_a_dropped_query_and_no_heading_fetch_nothing():
    assert agent.job_page_posting(None, "https://a.test/careers/apply?id=5", []) is None


@pytest.mark.parametrize("question,open_", [
    ("Have you previously worked at Beta Health?", True),
    ("Have you ever worked for Beta Health? If yes, describe your role here.", True),
    ("Please share with us whether you have ever been employed by Beta Health", True),
    ("Have you worked here before?", False), ("Have you previously worked for us?", False),
])
def test_here_and_us_count_only_after_the_work_verb(question, open_):
    meaning = agent.Meaning("prior_employment", polarity="positive")
    assert agent.Run.names_another_company(meaning, question, "Acme") is open_


def test_a_referrer_named_after_by_is_left_to_the_person():
    meaning = agent.Meaning("referred", polarity="positive")
    assert agent.Run.names_another_company(meaning, "Were you referred by a Beta employee?", "Acme") is True


def test_answers_saved_under_the_name_with_its_legal_form_are_still_found():
    from hireloop.profile import kept_under
    old = {"q|a.test|acme inc": "kept"}
    assert kept_under(old, "q", "a.test|acme") == "kept"
    assert kept_under(old, "q", "b.test|acme") is None and kept_under(old, "q", "a.test|acme health") is None


@pytest.mark.parametrize("question,open_", [
    ("Have you ever worked for Beta Health? If so, what was your position at the company?", True),
    ("Have you ever worked for Beta Health, a subsidiary of our company?", True),
    ("Have you ever worked for Beta Health, an Acme company?", True),
    ("Have you ever worked for Acme Health?", True),
    ("Have you ever worked for Acme?", False), ("Have you been employed by this company?", False),
    ("Have you ever worked for Acme Inc.?", False), ("Have you worked for Acme Inc Health?", True),
    ("Have you previously been employed at Acme for any length of time?", False),
    ("Have you ever been employed at Acme at any time?", False),
    ("Have you worked here before?", False), ("Are you a former Acme employee?", False),
])
def test_this_company_counts_only_as_what_the_work_verb_points_at(question, open_):
    meaning = agent.Meaning("prior_employment", polarity="positive")
    assert agent.Run.names_another_company(meaning, question, "Acme") is open_


def test_two_old_keys_for_one_name_answer_nothing():
    from hireloop.profile import kept_under
    assert kept_under({"q|a.test|acme inc": "one", "q|a.test|acme gmbh": "two"}, "q", "a.test|acme") is None
