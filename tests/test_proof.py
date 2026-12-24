"""A Yes the CV proves, and a Yes or No that where the person lives proves. Everything else is asked."""

import pytest

from hireloop import proof


def line(n, kind, text, not_done=False):
    return {"n": n, "text": text, "kind": kind, "not_done": not_done}


LINES = [line(0, "skills", "Python, TypeScript, PostgreSQL, Go"), line(1, "job", "Built a WebSocket feed in Python"),
         line(2, "project", "A dashboard over web APIs"), line(3, "other", "Kubernetes enthusiast"),
         line(4, "job", "Want to learn Rust", True), line(5, "education", "Course on real-time data")]
SKILLS = [{"name": "Python"}, {"name": "Go"}, {"name": "Figma"}]


def has(label, parts, need="any", degree="none", more=()):
    return proof.has_skill({"parts": parts, "need": need, "degree": degree, "more": list(more)}, label, SKILLS, LINES)


FIRST = "Do you have strong programming skills in Python and/or TypeScript/JavaScript?"
SECOND = "Do you have experience with web APIs, WebSockets, or real-time data?"


def test_the_operators_two_questions_are_proven_and_say_from_where():
    assert has(FIRST, ["Python", "TypeScript", "JavaScript"], degree="strong") == [1]
    assert has(SECOND, ["web APIs", "WebSockets", "real-time data"]) == [2, 1]


@pytest.mark.parametrize("label, parts, extra", [
    ("Do you have experience with Rust?", ["Rust"], {}),  # a wish
    ("Do you have experience with Kubernetes?", ["Kubernetes"], {}),  # no job, project or skills line
    ("Do you have experience with Elixir?", ["Elixir"], {}),
    ("Do you have experience with Python and Elixir?", ["Python", "Elixir"], {"need": "all"}),
    ("Do you have strong skills in PostgreSQL?", ["PostgreSQL"], {"degree": "strong"}),  # only in the list
    ("Are you an expert in Python?", ["Python"], {"degree": "expert"}),
    ("Do you have experience with Python in production?", ["Python"], {"more": ["in production"]}),
    ("Do you have 5 years of experience with Python?", ["Python"], {}),
    ("Do you have experience with Python since 2020?", ["Python"], {}),
    ("Do you have experience with Java?", ["Python"], {}),  # a part the question never said
    ("Do you have experience with R?", ["R"], {}),  # a short name that the list does not hold
    ("Do you have experience with go-to-market?", [], {}),
])
def test_anything_not_proven_is_asked(label, parts, extra):
    assert has(label, parts, **extra) is None


def test_a_short_name_counts_only_as_the_list_writes_it():
    assert has("Do you have experience with Go?", ["Go"]) == [0]
    assert has("Do you have experience with go?", ["go"]) is None


SF = {"places": [{"name": "San Francisco", "country": "US"}, {"name": "New York", "country": "US"},
                 {"name": "London", "country": "GB"}], "more": []}
ASKED = "Are you located in San Francisco, New York or London?"


@pytest.mark.parametrize("facts, expected", [
    ({"city": "London", "country_of_residence": "GB"}, "yes"),
    ({"city": "Lahore", "country_of_residence": "PK"}, "no"),
    ({"city": "Oakland", "country_of_residence": "US"}, None),
    ({"city": "London", "country_of_residence": "CA"}, None),  # London in Ontario: never a No by the AI's country
    ({"city": "Lahore"}, None),
    ({}, None),
])
def test_where_the_person_lives_proves_it(facts, expected):
    assert proof.located(SF, ASKED, facts) == expected


@pytest.mark.parametrize("places, label, more", [
    ([{"name": "EMEA", "country": None}], "Are you located in EMEA?", []),  # disputed for Pakistan
    ([{"name": "the Alps", "country": None}], "Are you located in the Alps?", []),  # a region no table knows
    (SF["places"], ASKED[:-1] + " or willing to relocate?", []),
    (SF["places"], ASKED, ["or able to commute"]),
    ([{"name": "Berlin", "country": "DE"}], ASKED, []),  # a place the question never named
    ([], ASKED, []),
])
def test_a_region_or_a_second_condition_is_never_a_no(places, label, more):
    assert proof.located({"places": places, "more": more}, label, {"city": "Lahore", "country_of_residence": "PK"}) is None


def test_a_known_group_the_person_is_surely_outside_is_a_no():
    """arch's ruling D: the table of groups, not a gap, says it."""
    detail = {"places": [{"name": "Europe", "country": None}], "more": []}
    assert proof.located(detail, "Are you located in Europe?", {"country_of_residence": "PK"}) == "no"


def test_a_country_that_is_named_is_the_persons():
    detail = {"places": [{"name": "Pakistan", "country": "PK"}], "more": []}
    assert proof.located(detail, "Are you located in Pakistan?", {"country_of_residence": "PK"}) == "yes"


@pytest.mark.parametrize("asked, said, city, home, expected", [
    ("Hyderabad", "IN", "Hyderabad", "PK", None),
    ("Hyderabad", "PK", "Hyderabad", "PK", "yes"),
    ("Hyderabad", None, "Hyderabad", "PK", "yes"),
    ("San Jose", "US", "San Jose", "CR", None),
    ("Cambridge", "US", "Cambridge", "GB", None),
    ("Lahore", "PK", "Lahore", "PK", "yes"),
    ("Karachi", "PK", "Lahore", "PK", None),
])
def test_a_city_spelled_like_the_persons_own_is_never_a_no(asked, said, city, home, expected):
    detail = {"places": [{"name": asked, "country": said}], "more": []}
    facts = {"city": city, "country_of_residence": home}
    assert proof.located(detail, f"Are you based in {asked}?", facts) == expected
