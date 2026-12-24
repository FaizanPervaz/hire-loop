"""Whose answer is it: host plus the company name the page states, never a piece of the path (ini-51r.43)."""

import json
from pathlib import Path

import pytest

from hireloop import agent, posting
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "why do you want to work here"


def form(company="", title="Apply", extra=""):
    data = (f'<script type="application/ld+json">{{"@type": "JobPosting", "title": "Engineer",'
            f' "hiringOrganization": {{"name": "{company}"}}}}</script>') if company else ""
    title = "Engineer" if title == "Apply" else title
    return (f'<!doctype html><title>{title}</title>{data}<form><label for="w">Why do you want to work here?*</label>'
            f'<input id="w" required>{extra}<button>Submit application</button></form>')


@pytest.fixture(autouse=True)
def reads_nothing(monkeypatch):
    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def apply(page, tmp_path, url, body, book=None, agreed=None, once=None, lent=False):
    """One run. Returns (end line, what the question box holds, the answer key logged)."""
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data |= {"answer_book": book or {}, "agreed": agreed or {}, "once": once or []}
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(data), encoding="utf-8")
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    try:
        end = agent.run(page, url, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", profile_path=profile,
                        lent=lent)
        held = page.locator("#w").input_value()
    finally:
        page.unroute("**/*")
    lines = (tmp_path / "runs" / f"{end['run_id']}.jsonl").read_text(encoding="utf-8").splitlines()
    start = next(line for line in map(json.loads, lines) if line["event"] == "run_start")
    return end, held, start["answer_key"]


def book(key, text="I admire Alpha Bank"):
    return {f"{QUESTION}|{key}": text}


def test_the_key_is_the_host_and_the_name_the_page_states(page, tmp_path):
    _, held, key = apply(page, tmp_path, "https://a.test/apply/1", form("Alpha Bank"), book("a.test|alpha bank"))
    assert key == "a.test|alpha bank" and held == "I admire Alpha Bank"


@pytest.mark.parametrize("first,second", [
    (("https://a.test/apply/1", "Alpha Bank"), ("https://b.test/apply/2", "Beta Corp")),
    (("https://alpha.teamtailor.com/jobs/1", "Alpha"), ("https://beta.teamtailor.com/jobs/2", "Beta")),
    (("https://apply.workable.com/alpha/j/1", "Alpha"), ("https://apply.workable.com/beta/j/2", "Beta")),
    (("https://boards.example.test/jobs/1", "Alpha"), ("https://boards.example.test/jobs/2", "Beta")),
    (("https://a.test/apply/1", ""), ("https://b.test/apply/2", "")),
])
def test_one_companys_answer_never_reaches_another(page, tmp_path, first, second):
    _, _, key = apply(page, tmp_path, first[0], form(first[1]))
    old_shapes = book("apply") | book("jobs") | book(second[0].split("/")[3])
    end, held, other = apply(page, tmp_path, second[0], form(second[1]), old_shapes | (book(key) if key else {}))
    assert held == "" and end["outcome"] != "ready" and (other != key or key is None)


def test_a_page_without_a_sure_name_has_no_key_and_takes_only_what_was_lent(page, tmp_path):
    _, held, key = apply(page, tmp_path, "https://a.test/apply/1", form(), book("a.test|apply") | book("apply"))
    assert key is None and held == ""
    _, held, _ = apply(page, tmp_path, "https://a.test/apply/1", form(), book("*run", "Because of this run"),
                       once=[f"{QUESTION}|*run"], lent=True)
    assert held == "Because of this run"


@pytest.mark.parametrize("posted,key", [
    (("Alpha", None), "a.test|alpha"), (("Alpha", "Alpha"), "a.test|alpha"), ((None, None), None),
    (("Alpha", "Beta"), None),
])
def test_only_the_jobs_own_posting_names_the_company(posted, key):
    assert agent.answer_key("https://a.test/apply/1", *posted) == key


def test_a_page_title_alone_is_no_sure_name(page, tmp_path):
    _, held, key = apply(page, tmp_path, "https://a.test/apply/1", form(title="Engineer at Alpha"),
                         book("a.test|alpha"))
    assert key is None and held == ""


def test_an_agreement_is_reused_only_for_the_same_company(page, tmp_path):
    box = '<label><input type="checkbox" id="c" required>I accept the zorp terms.*</label>'
    agreed = {"i accept the zorp terms|a.test|alpha bank": "2026-12-24", "i accept the zorp terms": "2026-12-24"}
    apply(page, tmp_path, "https://a.test/apply/1", form("Alpha Bank", extra=box), book("a.test|alpha bank"), agreed)
    assert page.locator("#c").is_checked()
    apply(page, tmp_path, "https://b.test/apply/2", form("Beta Corp", extra=box), {}, agreed)
    assert not page.locator("#c").is_checked()


def test_no_employer_answer_is_given_about_a_piece_of_the_address(page, tmp_path):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    assert agent.job_of("https://a.test/apply/1").company_name == ""
    job = agent.job_of("https://boards.greenhouse.io/acme/jobs/1")
    assert (job.company_name, job.wording_name) == ("", "acme")
    assert data  # the profile is read by the run above


def posted(url="", title="Software Engineer", company="Other Corp"):
    data = {"@type": "JobPosting", "title": title, "hiringOrganization": {"name": company},
            "jobLocation": {"address": {"addressCountry": "US"}}} | ({"url": url} if url else {})
    return {"ld": [json.dumps(data)]}


@pytest.mark.parametrize("opened,stated,title,headings", [
    ("https://a.test/careers/job?gh_jid=123", "https://a.test/careers/job?gh_jid=999", "Careers", []),
    ("https://a.test/embed/job_app?token=1", "https://a.test/embed/job_app?token=2", "Careers", []),
    ("https://a.test/jobs/1", "https://a.test/jobs/2", "Software Engineer", ["Software Engineer"]),
    ("https://a.test/careers/berlin/7", "https://a.test/careers", "Careers", []),
    ("https://a.test/acme/jobs/1", "https://a.test/acme", "Careers", []),
    ("https://a.test/jobs/1", "", "Careers", ["Software Engineer - Berlin"]),
    ("https://a.test/jobs/1", "", "Software Engineer - Berlin", []),
    ("https://a.test/jobs/1", "https://b.test/jobs/9", "Barista", []),
])
def test_another_jobs_posting_says_nothing(opened, stated, title, headings):
    assert posting.pick(posted(stated) | {"headings": headings}, opened, title) is None


@pytest.mark.parametrize("opened,stated,title", [
    ("https://a.test/jobs/1", "https://a.test/jobs/1", "Careers"),
    ("https://a.test/jobs/1/apply", "https://a.test/jobs/1", "Careers"),
    ("https://a.test/careers/job?gh_jid=123", "https://a.test/careers/job?gh_jid=123", "Careers"),
    ("https://a.test/jobs/1", "", "Software Engineer at Acme"),
])
def test_this_jobs_posting_counts(opened, stated, title):
    assert posting.pick(posted(stated), opened, title)["company"] == "Other Corp"


def test_a_company_hinted_by_the_title_is_reused_as_wording_and_never_as_the_employer(page, monkeypatch, tmp_path):
    """Two companies with titles and no posting data: one reading serves both, and neither answers as fact."""
    asked = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        asked.append(sent)
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "prior_employment", "country": None, "when": "past",
                                                      "polarity": "positive", "employer": "this"},
                             "options": {"Yes": "yes", "No": "no"}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    ends = []
    for host, name in (("a.test", "Alpha"), ("b.test", "Beta")):
        body = (f'<title>Engineer at {name}</title><form><fieldset><legend>Did you ever draw pay from {name}? *</legend>'
                '<label><input type="radio" name="q" value="y" required>Yes</label>'
                '<label><input type="radio" name="q" value="n" required>No</label></fieldset>'
                '<button>Hand in</button></form>')
        page.route("**/*", (lambda text: lambda route: route.fulfill(body=text, content_type="text/html"))(body))
        ends.append(agent.run(page, f"https://{host}/apply/1", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                              profile_path=ROOT / "profiles" / "test.json"))
        assert page.locator("input[name=q]:checked").count() == 0
        page.unroute("**/*")
    assert len(asked) == 1 and [e["outcome"] == "ready" for e in ends] == [False, False]


@pytest.mark.parametrize("meaning", ["prior_employment", "prior_interview", "conflict_of_interest", "product_user"])
def test_a_profile_wide_no_is_not_said_about_a_company_nobody_named(meaning):
    profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    profile.facts.update({meaning: False})
    asked = agent.Meaning(meaning, when="past", polarity="positive", employer="this")
    found = profile.answer(asked, agent.job_of("https://boards.greenhouse.io/acme/jobs/1"))
    assert type(found).__name__ == "MissingFact"


@pytest.mark.parametrize("opened,stated", [
    ("https://a.test/careers?job=12", "https://a.test/careers?job=13"),
    ("https://a.test/careers#/job/12", "https://a.test/careers#/job/13"),
    ("https://a.test/careers?lang=en", "https://a.test/careers?lang=en&role=7"),
])
def test_every_part_the_posting_states_must_be_in_the_opened_address(opened, stated):
    assert posting.pick(posted(stated, title="Barista"), opened, "Careers") is None
    assert posting.pick(posted(opened, title="Barista"), opened + ("" if "#" in opened else "&utm_source=x"),
                        "Careers")["company"] == "Other Corp"


# One country is named, whichever it is (arch C1); any disagreement is no single country.
@pytest.mark.parametrize("countries,expected", [
    (("US", "DE", ""), ("DE", "US")), (("US", "US", ""), ("US",)), ((None, "DE", ""), ("DE",)),
    ((None, "US", "San Francisco, CA, US"), ("US",)), ((None, None, "San Francisco, CA, US"), ("US",)),
    (("DE", None, "San Francisco, CA, US"), ("DE", "US")),
])
def test_pages_that_disagree_about_the_country_give_no_single_one(countries, expected):
    job_page, form_page, shown = countries
    data = [{"places": [{"country": c, "text": ""}]} if c else None for c in (job_page, form_page)]
    assert agent.job_countries(data, shown) == expected


@pytest.mark.parametrize("name", ["Confidential", "Anonymous", "Company", "n/a", "Confidential Company"])
def test_a_name_that_names_nobody_is_no_name(name):
    assert agent.stated_name(name, None) == "" and agent.answer_key("https://a.test/1", name, None) is None


def test_what_was_typed_just_now_wins_over_the_saved_answer(page, tmp_path):
    _, held, _ = apply(page, tmp_path, "https://a.test/apply/1", form("Alpha Bank"),
                       book("a.test|alpha bank", "Saved before") | book("*run", "Typed just now"),
                       once=[f"{QUESTION}|*run"], lent=True)
    assert held == "Typed just now"


@pytest.mark.parametrize("text,filled", [("I admire Alpha Bank.", False), ("I like what Zorp Ltd builds.", False),
                                         ("I want to build careful software.", True)])
def test_the_standard_text_is_filled_only_when_it_names_no_company(page, monkeypatch, tmp_path, text, filled):
    """arch K4: "I admire Alpha Bank." was filled into Acme's form, which ended ready."""
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"why_company": text, "prior_employers": ["Alpha Bank"]}
    data["answer_book"] = {f"something|jobs.test|zorp": "x"}
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(data), encoding="utf-8")
    body = ('<title>Join</title><form><label for="w">Why do you want to work at Acme?*</label><input id="w" required>'
            '<button>Submit application</button></form>')
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    try:
        agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=Acme&token=1", cache_dir=tmp_path / "c",
                  runs_dir=tmp_path / "r", profile_path=profile)
        assert page.locator("#w").input_value() == (text if filled else "")
    finally:
        page.unroute("**/*")


def test_a_left_over_lent_answer_is_ignored_unless_the_run_was_told(page, tmp_path):
    """arch K3: the app was killed, and "for this application only" reached the next company."""
    _, held, _ = apply(page, tmp_path, "https://b.test/apply/1", form("Beta Corp"), book("*run", "For Alpha only"),
                       {"i accept the zorp terms|*run": "2026-12-24"})
    assert held == ""


@pytest.mark.parametrize("opened", ["https://a.test/careers?job=12", "https://a.test/careers#/job/12"])
def test_an_address_that_holds_more_than_the_posting_states_needs_the_title_too(opened):
    listing = posted("https://a.test/careers", title="Barista")
    assert posting.pick(listing, opened, "Careers") is None
    assert posting.pick(listing, opened, "Barista")["company"] == "Other Corp"
    assert posting.pick(listing, "https://a.test/careers?utm_source=x", "Careers")["company"] == "Other Corp"


@pytest.mark.parametrize("lent, expected", [
    (False, ""), ({"answer_book": {f"{QUESTION}|*run": "Over the channel"}, "agreed": {}}, "Over the channel"),
    ({"answer_book": {}, "agreed": {}}, ""),
])
def test_a_lent_entry_left_in_the_file_is_never_read(page, tmp_path, lent, expected):
    _, held, _ = apply(page, tmp_path, "https://a.test/apply/1", form(), book("*run", "Left in the file"), lent=lent)
    assert held == expected


@pytest.mark.parametrize("meaning", ["preferred_name", "preferred_office", "preferred_coding_language"])
def test_a_preferred_something_is_not_a_referral(meaning):
    """"Preferred" holds the letters "referr": Preferred Name was left open on every page naming no company."""
    profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    profile.facts[meaning] = "Python"
    found = profile.answer(agent.Meaning(meaning), agent.job_of("https://boards.greenhouse.io/acme/jobs/1"),
                           "Preferred", ())
    assert getattr(found, "text", None) == "Python"


@pytest.mark.parametrize("meaning", ["referred", "referred_name", "referred_office", "referral"])
def test_a_referral_question_still_needs_a_sure_company(meaning):
    profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    profile.facts[meaning] = "Sam"
    found = profile.answer(agent.Meaning(meaning), agent.job_of("https://boards.greenhouse.io/acme/jobs/1"), "x", ())
    assert type(found).__name__ == "MissingFact"
