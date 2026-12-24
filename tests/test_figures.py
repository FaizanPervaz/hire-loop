"""A question that holds a number or a limit is answered only when the person's fact can be compared with it."""

import json
from pathlib import Path

import pytest

from hireloop import agent, limits, profile as profiles
from hireloop.browser import open_page
from hireloop.types import Meaning

ROOT = Path(__file__).resolve().parents[1]
NIUM = "At Nium we require at least 3 days in the office, are you able to adhere to this?"
FACTS = {"onsite_days_per_week_max": "2", "years_experience": "5", "willing_onsite": True}


def judge(meaning, text, answer="yes", polarity=None, **facts):
    return limits.judge(Meaning(meaning, polarity=polarity), text, answer, FACTS | facts)


@pytest.mark.parametrize("text,expected", [
    (NIUM, "no"),
    ("Can you work in the office 3 days a week?", "no"),
    ("Are you able to be on site three days per week?", "no"),
    ("Can you commute to the office 4+ days a week?", "no"),
    ("Are you happy to be in the office more than 2 days a week?", "no"),
    ("Can you be in the office 1 to 2 days a week?", "yes"),
    ("This hybrid role is 2 days a week in the office. Does that work for you?", "yes"),
    ("Can you come in up to 2 days a week?", "yes"),
    ("Can you come in up to 3 days a week?", None),
    ("Can you be in the office 2-3 days a week?", None),
    ("Can you be on site 50% of the time?", None),
    ("Are you able to work in our hybrid model?", "yes"),
    ("Can you be in the office 2 days a month?", None),
    ("Can you be in the office between 2 and 3 days a week?", None),
    ("Are you able to work fully on site?", "no"),
    ("Are you able to work full-time in the office?", "no"),
    ("Can you be in the office every day?", "no"),
    ("This is a full-time role. Are you happy to work on site?", "yes"),
])
def test_days_on_site_against_the_persons_maximum(text, expected):
    assert judge("willing_onsite", text) == expected


@pytest.mark.parametrize("meaning,text,expected", [
    ("years_experience", "Do you have at least 3 years of experience?", "yes"),
    ("years_experience", "Do you have 5+ years of experience?", "yes"),
    ("years_experience", "Do you have at least 8 years of experience?", None),
    ("years_experience", "Do you have less than 2 years of experience?", None),
    ("willing_to_relocate", "Can you relocate within 4 weeks?", None),
    ("willing_onsite", "Can you travel 40% of the time and be on site?", None),
    ("start_date", "Can you start before 1 March?", None),
    ("salary_expectation", "Are you happy with a salary of $90,000?", None),
    ("notice_period", "Is your notice period less than 2 weeks?", None),
    ("prior_employment", "Have you worked for us in the last 2 years?", None),
    ("at_least_18", "Are you 18 years or older?", "yes"),
    ("at_least_18", "Are you at least 21 years old?", None),
    ("willing_to_relocate", "Are you willing to relocate?", "yes"),
    ("willing_to_relocate", "Would you move here on an H-1B visa with our 401(k)?", "yes"),
    ("willing_onsite", "Our office at 221 Baker Street, open 24/7 since 2019. Can you work there?", "yes"),
    ("willing_to_relocate", "Do you live within 30 miles, or will you move?", None),
])
def test_every_yes_with_a_figure_needs_a_fact_that_can_be_compared(meaning, text, expected):
    assert judge(meaning, text) == expected


@pytest.mark.parametrize("most,expected", [("2", "no"), (2, "no"), ("5", "yes"), (5, "yes"), (0, "no"), ("2-3", None),
                                          ("", None), (None, None)])
def test_the_persons_maximum_as_text_or_number_and_neither_asks(most, expected):
    assert judge("willing_onsite", NIUM, onsite_days_per_week_max=most) == expected


PLACES = {"relocation_places": ["Seattle, WA", "Austin, TX"], "city": "San Francisco"}


@pytest.mark.parametrize("meaning,text,place,expected", [
    ("willing_to_relocate", "Are you currently based in, or open to relocate to Stockholm?\nI am open to relocate", "", None),
    ("willing_to_relocate", "Are you open to relocate to Mumbai?", "", None),
    ("willing_to_relocate", "Are you willing to relocate to Seattle?", "Stockholm, Sweden", "yes"),
    ("willing_to_relocate", "Are you willing to relocate?", "Stockholm, Sweden", None),
    ("willing_to_relocate", "Are you willing to relocate?", "Austin, TX", "yes"),
    ("willing_to_relocate", "Are you willing to relocate?", "", None),
    ("willing_onsite", "Can you work from our London office?", "", None),
    ("willing_onsite", "Are you able to work in the office?", "San Francisco, CA", "yes"),
    ("willing_onsite", "Are you able to work in the office?", "Stockholm", None),
    ("willing_onsite", "Are you able to work in our hybrid model?", "", "yes"),
    ("willing_onsite", "Are you happy to spend at least 50% of your time at the office?", "San Francisco", None),
])
def test_a_yes_to_a_place_needs_a_place_the_person_would_move_to(meaning, text, place, expected):
    assert limits.judge(Meaning(meaning), text, "yes", FACTS | PLACES, place) == expected


def test_a_listed_place_is_its_city_not_its_state_or_country(tmp_path):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"]["relocation_places"] = ["Seattle, Washington, United States"]
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    facts = profiles.load(tmp_path / "p.json").facts
    assert limits.judge(Meaning("willing_to_relocate"), "Relocate to Austin, Washington?", "yes", facts, "") is None


def test_work_status_keeps_its_times_and_loses_its_hours_and_a_no_stays():
    assert judge("needs_sponsorship", "Will you need sponsorship within the next 2 years?", "no") == "no"
    assert judge("work_authorized", "Are you authorised to work 40 hours per week?") is None
    assert judge("government_official", "Were you a government official in the last 5 years?", "no") == "no"
    assert judge("privacy_ack", "I agree my data is kept for 24 months.") is None  # a box to agree to is theirs
    assert judge("willing_onsite", "Can you come to the office?\nYes, 3 days a week\nNo") == "no"


@pytest.mark.parametrize("label,picked", [("Can you be in the office 2 days a week?", "Yes"), (NIUM, "No"), ("Can you come in up to 3 days a week?", None)])
def test_the_whole_run_never_says_yes_to_more_days_than_the_person_gave(tmp_path, monkeypatch, label, picked):
    """As seen on a public form: read as willing to work on site, the number was never compared."""
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "willing_onsite", "polarity": "positive"}, "options": {"Yes": "yes", "No": "no"}}
        for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= FACTS
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = (f'<form><fieldset><legend>{label} *</legend><label><input type="radio" name="q" value="Yes" required>Yes</label>'
            '<label><input type="radio" name="q" value="No" required>No</label></fieldset>'
            '<button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html; charset=utf-8"))
        end = agent.run(page, "https://jobs.example.test/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=person)
        chosen = page.locator("input[name=q]:checked")
        assert (chosen.get_attribute("value") if chosen.count() else None) == picked
    assert end["outcome"] == ("ready" if picked else "needs_person"), end["reason"]
