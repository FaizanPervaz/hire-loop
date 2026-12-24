"""E2E on H: "British Citizen / Visa Required / Visa Holder" follows from citizenship and the sponsorship statement."""

import json

import pytest

from hireloop import agent, meanings
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.types import Field, Option
from tests.test_real_person import ROOT

OPTIONS = ("British Citizen", "Visa Required", "Visa Holder")
NEEDS = {"needs_sponsorship_now": True, "needs_sponsorship_future": True}


def chosen(country, status, citizenship, options=OPTIONS):
    field = Field(key="q", label="Q", control="radio", options=tuple(Option(o) for o in options))
    found = meanings.standing_option(field, country, status, citizenship)
    return found and found.label


@pytest.mark.parametrize("country, status, citizenship, expected", [
    ("GB", None, ["GB"], "British Citizen"),
    ("GB", NEEDS, ["PK"], "Visa Required"),
    ("GB", None, ["PK"], None),
    ("GB", NEEDS | {"authorized": True}, ["PK"], None),  # may work already, perhaps on a visa: the person's
    ("DE", NEEDS, ["PK"], None),  # the citizen choice is of another country
    (None, NEEDS, ["PK"], None),
])
def test_the_choice_that_is_true(country, status, citizenship, expected):
    assert chosen(country, status, citizenship) == expected


def test_without_both_choices_nothing_is_decided_here():
    assert chosen("GB", NEEDS, ["PK"], ("Yes", "No")) is None
    assert chosen("GB", NEEDS, ["PK"], ("British Citizen", "Other")) is None


FORM = ('<form><fieldset><legend>Are you legally eligible to work in the UK?*</legend>'
        + "".join(f'<label><input type="radio" name="e" value="{n}" required> {o}</label>' for n, o in enumerate(OPTIONS))
        + "</fieldset><button>Submit application</button></form>")


def test_a_run_picks_visa_required(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["work_status"] = {}
    data["facts"] |= {"citizenship": ["PK"], "sponsorship_elsewhere": True, "country_of_residence": "PK"}
    home.save_profile(folder, data)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache", profile_path=folder / "profile.json",
                  runs_dir=folder / "runs", no_ai=True)
        assert [page.locator("input[name=e]").nth(n).is_checked() for n in range(3)] == [False, True, False]
