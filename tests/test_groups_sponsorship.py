"""D and F by arch's ruling (ini-51r.46): groups of countries, and sponsorship with no country in the question."""

import json

import pytest

from hireloop import agent, profile, proof
from hireloop.types import Job, Meaning


def based(group, home):
    detail = {"places": [{"name": group, "country": None}]}
    return proof.located(detail, f"Are you based in {group}?", {"country_of_residence": home, "city": "Lahore"})


@pytest.mark.parametrize("group, expected", [
    ("Europe", "no"), ("the EU", "no"), ("North America", "no"), ("Asia", "yes"), ("South Asia", "yes"), ("EMEA", None),
    ("APAC", None), ("the Middle East", None), ("Latin America", "no"), ("the Sunbelt", None),
])
def test_the_groups_for_someone_in_pakistan(group, expected):
    assert based(group, "PK") == expected


@pytest.mark.parametrize("group, home, expected", [
    ("Europe", "DE", "yes"), ("Europe", "GB", "yes"), ("the EU", "GB", "no"), ("the EU", "CH", "no"),
    ("the EEA", "NO", "yes"), ("the EU", "NO", "no"), ("the EU", "CY", "yes"), ("Europe", "TR", None),
    ("Europe", "RU", None), ("Europe", "US", "no"), ("the Middle East", "EG", None), ("North America", "MX", None),
    ("Latin America", "GT", None), ("Latin America", "BR", "yes"), ("EMEA", "FR", "yes"), ("APAC", "AU", "yes"),
])
def test_disputed_is_open_and_the_exact_lists_are_exact(group, home, expected):
    assert based(group, home) == expected


def test_a_group_and_a_country_named_together():
    detail = {"places": [{"name": "Europe", "country": None}, {"name": "Pakistan", "country": "PK"}]}
    label = "Are you based in Europe or Pakistan?"
    assert proof.located(detail, label, {"country_of_residence": "PK"}) == "yes"
    assert proof.located(detail, label, {"country_of_residence": "US"}) == "no"


@pytest.mark.parametrize("places, shown, expected", [
    ([{"country": "DE", "text": "Berlin"}], "", ("DE",)),
    ([{"country": "United Kingdom", "text": "London"}], "", ("GB",)),
    ([{"country": "GB", "text": ""}, {"country": "US", "text": ""}], "", ("GB", "US")),
    ([{"country": "", "text": "Athens, Greece"}], "", ("GR",)),
    ([], "Berlin, Germany", ("DE",)),
    ([], "Remote", ()), ([{"country": "DE", "text": ""}, {"country": "", "text": "Somewhere"}], "", ()), ([], "", ()),
])
def test_the_countries_of_a_job(places, shown, expected):
    assert agent.job_countries([{"places": places}] if places else [], shown) == expected


def person(tmp_path, **facts):
    data = {"schema": 1, "id": "me", "fictional": True, "work_status": {"PK": {"authorized": True,
            "needs_sponsorship_now": False, "needs_sponsorship_future": False}}, "consents": {}, "answer_book": {},
            "facts": {"country_of_residence": "PK", "sponsorship_elsewhere": True} | facts}
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return profile.load(path)


NEEDS = Meaning("needs_sponsorship", "JOB", "now_or_future", "positive", None)


@pytest.mark.parametrize("countries, expected", [
    (("US",), "Yes"), (("PK",), "No"), (("GB", "US"), "Yes"), (("PK", "AE"), None), ((), None),
])
def test_sponsorship_is_answered_for_the_jobs_countries_only(tmp_path, countries, expected):
    job = Job("u", "g", "c", "1", None, "C", countries=countries)
    found = person(tmp_path).answer(NEEDS, job, "Will you require sponsorship for a work visa?", ("Yes", "No"))
    assert getattr(found, "text", None) == expected


FORM = """<title>Engineer at Acme</title>{data}<form><label for="s">Will you now or in the future require sponsorship
for a work visa?*</label><select id="s" required><option value="">Select</option><option>Yes</option>
<option>No</option></select><button>Submit application</button></form>"""


@pytest.mark.parametrize("places, held, said", [
    (["DE"], "Yes", None), (["DE", "PK"], "", "differs"), ([], "", "does not say in which country")])
def test_the_whole_way_from_the_posting(tmp_path, places, held, said):
    from hireloop.browser import open_page

    data = {"@type": "JobPosting", "title": "Engineer", "hiringOrganization": {"name": "Acme"},
            "jobLocation": [{"@type": "Place", "address": {"addressCountry": code}} for code in places]}
    body = FORM.format(data=f'<script type="application/ld+json">{json.dumps(data)}</script>')
    person(tmp_path)
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=tmp_path / "p.json", no_ai=True)
        value = page.locator("#s").input_value()
    assert value == held, end["reason"]
    if said:
        assert said in (tmp_path / "r" / f"{end['run_id']}.jsonl").read_text(encoding="utf-8")


# arch W1 to W3 (the place of a job) and D1 (a narrowed group). An empty answer is safe; a wrong country is not.
@pytest.mark.parametrize("shown, expected", [
    ("US, Canada", ("CA", "US")), ("Germany, France", ("DE", "FR")), ("Remote, US, Canada", ("CA", "US")),
    ("United States, United Kingdom, Germany", ("DE", "GB", "US")), ("Germany / France", ("DE", "FR")),
    ("San Francisco, CA", ("US",)), ("Atlanta, Georgia", ("US",)), ("Portland, OR", ("US",)), ("London, ON", ("CA",)),
    ("London, Ontario", ("CA",)), ("Paris, TX", ("US",)), ("New York, NY | London, UK", ("GB", "US")),
    ("Remote, Germany", ("DE",)), ("Remote (Germany)", ("DE",)), ("Remote - US", ("US",)),
    ("Chennai, IN", ()), ("Bogota, CO", ()), ("Tel Aviv, IL", ()), ("Buenos Aires, AR", ()), ("Wilmington, DE", ()),
    ("Tbilisi, Georgia", ()), ("Remote, not US", ()), ("Anywhere except US", ()), ("Remote (Europe)", ()),
    ("Remote - EMEA", ()), ("Hyderabad", ()), ("London; Berlin; Remote", ()),
])
def test_where_a_job_is_never_names_a_wrong_country(shown, expected):
    assert agent.job_countries([], shown) == expected
    assert agent.country_of(shown) == ("US" if expected == ("US",) else None)


@pytest.mark.parametrize("label, group, home", [
    ("Are you based in Europe excluding the UK?", "Europe", "GB"), ("Are you based in Europe but outside the EU?", "Europe", "DE"),
    ("Are you based in Western Europe?", "Europe", "PL"), ("Are you based in Southeast Asia?", "Asia", "PK"),
    ("Are you based in Central Asia?", "Asia", "PK"), ("Are you based outside Europe?", "Europe", "PK"),
    ("Are you not based in Europe?", "Europe", "PK"), ("Are you based in Europe outside Germany?", "Europe", "DE"),
])
def test_a_narrowed_or_turned_group_stays_open(label, group, home):
    detail = {"places": [{"name": group, "country": None}]}
    assert proof.located(detail, label, {"country_of_residence": home}) is None


def test_saying_nothing_about_a_country_is_said_as_that(tmp_path):
    person(tmp_path, sponsorship_elsewhere=False)
    job = Job("u", "g", "c", "1", None, "C", countries=("PK", "DE"))
    assert person(tmp_path, sponsorship_elsewhere=False).status_in("DE") is None and job.countries


@pytest.mark.parametrize("shown, expected", [
    ("London, New York", ()), ("Berlin, San Francisco, CA", ()), ("London, Austin, TX", ()), ("Berlin, Seattle", ()),
    ("London, New York, US", ()), ("London, San Francisco, CA, USA", ()),
    ("San Francisco, California", ("US",)), ("New York, New York", ("US",)), ("New York, NY", ("US",)),
    ("Athens, Attica, Greece", ("GR",)), ("Berlin, Paris, France", ("FR",)),
])
def test_a_city_settles_only_itself_and_a_state_only_the_place_before_it(shown, expected):
    assert agent.job_countries([], shown) == expected


@pytest.mark.parametrize("place, expected", [
    ({"country": "", "text": "CA"}, ()), ({"country": "", "text": "IN"}, ()), ({"country": "", "text": "DE"}, ()),
    ({"country": "CA", "text": "Toronto"}, ("CA",)), ({"country": "IN", "text": ""}, ("IN",)),
])
def test_two_letters_are_a_country_only_in_the_country_field(place, expected):
    assert agent.job_countries([{"places": [place]}], "") == expected
