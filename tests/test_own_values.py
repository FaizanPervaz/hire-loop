"""Two wrong values seen live: a link in a box for another service, and "decline all" over a given answer."""

import json
from types import SimpleNamespace

import pytest

from hireloop import agent, profile
from hireloop.types import Field, Job, Meaning, Option

JOB = Job("u", "greenhouse", "acme", "1", "US", "Acme")
FACTS = {"linkedin": "https://www.linkedin.com/in/robin", "github": "https://github.com/robin",
         "website": "https://robin.dev", "other_links": ["https://x.com/robin", "https://robin.github.io"]}


def person(tmp_path, **facts):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "answer_book": {}, "facts": facts}), encoding="utf-8")
    return profile.load(path)


@pytest.mark.parametrize("meaning, label, expected", [
    ("website", "Twitter", "https://x.com/robin"), ("website", "X (formerly Twitter) profile", "https://x.com/robin"),
    ("linkedin", "LinkedIn Profile*", FACTS["linkedin"]), ("github", "GitHub URL", FACTS["github"]),
    ("website", "Website", FACTS["website"]), ("website", "Portfolio or GitHub", FACTS["website"]),
    ("website", "Behance", None), ("other_links", "Dribbble profile", None), ("website", "Stack Overflow", None),
])
def test_a_box_that_names_a_service_gets_only_a_link_of_that_service(tmp_path, meaning, label, expected):
    found = person(tmp_path, **FACTS).answer(Meaning(meaning), JOB, label)
    assert getattr(found, "text", None) == expected, found


def test_a_page_of_ones_own_on_a_services_host_is_not_the_profile_there(tmp_path):
    facts = {"website": "https://robin.github.io"}
    assert isinstance(person(tmp_path, **facts).answer(Meaning("github"), JOB, "GitHub"), profile.MissingFact)


def test_decline_all_is_only_for_what_was_not_answered(tmp_path):
    held = person(tmp_path, decline_voluntary=True, gender="Woman")
    assert held.facts["gender"] == "Woman" and held.facts["veteran_status"] == "decline"


@pytest.mark.parametrize("label, facts, declined", [
    ("Pronouns", {"pronouns": ["They/them"]}, False), ("Pronouns", {}, True),
    ("What is your gender?", {"gender": "Woman"}, False), ("What is your race or ethnicity?", {"gender": "Woman"}, True),
    ("Veteran status", {"veteran_status": "I am not a veteran"}, False), ("Disability status", {}, True),
])
def test_a_given_voluntary_answer_is_never_declined_for_you(label, facts, declined):
    run = SimpleNamespace(profile=SimpleNamespace(facts={"decline_voluntary": True} | facts))
    field = Field(key="k", label=label, control="select",
                  options=(Option("Something"), Option("I do not wish to answer")))
    assert (agent.Run.declined_for_you(run, field, Meaning("unknown")) is not None) is declined


@pytest.mark.parametrize("url, label, fits", [
    ("https://x.robin.example.com", "Twitter", False), ("https://github.robin.example.com", "GitHub", False),
    ("https://robin.medium.com", "Medium", True), ("https://www.linkedin.example.com/in/robin", "LinkedIn", True),
    ("https://uk.linkedin.com/in/robin", "LinkedIn", True), ("https://linkedin.co.uk/in/robin", "LinkedIn", True),
])
def test_only_the_sites_own_name_counts(tmp_path, url, label, fits):
    found = person(tmp_path, website=url).answer(Meaning("website"), JOB, label)
    assert (getattr(found, "text", None) == url) is fits, found
