"""A question that holds a number or a limit is answered only when the person's fact can be compared with it."""

import json
from pathlib import Path

import pytest

from hireloop import agent, limits
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.types import Meaning

ROOT = Path(__file__).resolve().parents[1]
NIUM = "At Nium we require at least 3 days in the office, are you able to adhere to this?"
FACTS = {"onsite_days_per_week_max": "2", "years_experience": "5", "willing_onsite": True}


def judge(meaning, text, answer="yes", polarity=None, **facts):
    return limits.judge(Meaning(meaning, polarity=polarity), text, answer, FACTS | facts)


ROWS = json.loads((ROOT / "tests" / "data" / "figures_questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("row", ROWS, ids=[row["question"][:60] for row in ROWS])
def test_archs_sentences_a_yes_only_when_proven_and_never_a_no(row):
    got = limits.judge(Meaning(row["meaning"], polarity="positive"), row["question"], "yes", row["facts"], row["place"])
    assert got != "no"  # the agent never says No to such a question on its own
    assert got is None or "yes" in row["right"], "a Yes that is not proven"


@pytest.mark.parametrize("meaning,text,place", [
    ("willing_onsite", "Can you be in the office 2 days a week?", ""),
    ("willing_onsite", "Can you work on site 1 to 2 days a week? (required)", ""),
    ("willing_onsite", "Are you comfortable with a hybrid schedule?\nYes\nNo", ""),
    ("years_experience", "Do you have at least 3 years of experience?", ""),
    ("at_least_18", "Are you 18 years or older?", ""),
    ("willing_to_relocate", "Are you willing to relocate?", ""),
    ("willing_to_relocate", "Would you move here on an H-1B visa with our 401(k)?", ""),
])
def test_a_plain_question_within_the_persons_details_is_answered(meaning, text, place):
    assert judge(meaning, text) == "yes"


@pytest.mark.parametrize("meaning,text", [
    ("willing_onsite", "Can you be in the office 2 days a week, including weekends?"),
    ("willing_onsite", "Can you be in the office 2 days a week if we ask for more later?"),
    ("willing_onsite", "Are you comfortable with a hybrid schedule that needs a car?"),
    ("willing_onsite", NIUM),
    ("years_experience", "Do you have at least 3 years of experience in Rust?"),
    ("at_least_18", "Are you 18 or older and licensed to drive?"),
])
def test_anything_left_over_is_asked(meaning, text):
    assert judge(meaning, text) is None


PLACES = {"relocation_places": ["Seattle, WA", "Austin, TX"], "city": "San Francisco"}


@pytest.mark.parametrize("meaning,text,place,expected", [
    ("willing_to_relocate", "Are you willing to relocate to Seattle?", "Stockholm, Sweden", "yes"),
    ("willing_to_relocate", "Are you willing to relocate?", "Austin, TX", "yes"),
    ("willing_to_relocate", "Are you willing to relocate?", "Stockholm, Sweden", None),
    ("willing_to_relocate", "Are you open to relocate to Mumbai?", "Austin, TX", None),
    ("willing_onsite", "Are you able to work in our hybrid model?", "San Francisco, CA", "yes"),
    ("willing_onsite", "Are you able to work in our hybrid model?", "", None),
])
def test_places(meaning, text, place, expected):
    assert limits.judge(Meaning(meaning), text, "yes", FACTS | PLACES | {"onsite_days_per_week_max": 5}, place) \
        == expected


@pytest.mark.parametrize("most,expected", [("2", "yes"), (2, "yes"), (5, "yes"), (1, None), (0, None), ("2-3", None),
                                          ("", None), (None, None)])
def test_the_persons_maximum_as_text_or_number_and_neither_asks(most, expected):
    text = "Can you be in the office 2 days a week?"
    assert judge("willing_onsite", text, onsite_days_per_week_max=most) == expected


def test_work_status_and_a_no_that_is_a_fact():
    assert judge("needs_sponsorship", "Will you need sponsorship within the next 2 years?", "no") == "no"
    assert judge("work_authorized", "Are you authorized to work in the US for at least the next 2 years?") is None
    assert judge("government_official", "Were you a government official in the last 5 years?", "no") == "no"
    assert judge("privacy_ack", "I agree my data is kept for 24 months.") is None  # a box to agree to is theirs
    assert judge("willing_onsite", NIUM, "no") == "no"  # their own "not willing" stands


@pytest.mark.parametrize("meaning,text", [
    ("willing_to_travel", "Are you willing to travel Monday to Thursday every week?"),
    ("willing_to_travel", "Are you willing to travel abroad for long stretches?"),
    ("work_authorized", "Are you authorized to work in the US beyond 2027?"),
    ("work_authorized", "Are you authorized to work in the US through June?"),
    ("prior_employment", "Did you work here on a Saturday?"),
])
def test_travel_needs_proof_and_any_count_day_or_month_is_asked(meaning, text):
    assert judge(meaning, text) is None


@pytest.mark.parametrize("text", ["Will you require sponsorship (i.e. H-1B visa) now or in the future?",
                                  "Do you need sponsorship to complete Form I-9 and join our 401(k)?"])
def test_the_names_of_visas_and_forms_are_no_figures(text):
    assert judge("needs_sponsorship", text) == "yes"


@pytest.mark.parametrize("question", [
    "Are you authorized to work in the US until mid-2027?", "Are you authorized to work through FY-2027?",
    "Are you authorized to work in the US on an E-3?", "Do you hold an H-1B?"])
@pytest.mark.parametrize("name", ["work_authorized", "authorized_without_sponsorship"])
def test_a_permission_beside_any_digit_is_asked(name, question):
    """arch B3: the names of visas are skipped for the need of sponsorship only."""
    assert judge(name, question) is None


def test_plain_travel_and_permission_are_still_answered():
    assert judge("willing_to_travel", "Are you willing to travel occasionally?") == "yes"
    assert judge("work_authorized", "May we ask: are you authorized to work in the US?") == "yes"


def test_an_answer_about_one_office_stays_with_the_company():
    ai = ("willing_onsite", "standard", None)
    assert view.keeps("Can you be in the office 3 days a week?", "k", ai, ["Yes", "No"])[0] != "profile"
    assert view.keeps("Are you able to work on site?", "k", ai, ["Yes", "No"])[0] == "profile"


@pytest.mark.parametrize("label,picked", [("Can you be in the office 2 days a week?", "Yes"), (NIUM, None), ("Can you come in up to 3 days a week?", None)])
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


# Item 4: nothing of the person says from when; a date or a start is asked, also with no day limit and no places.
NO_LIMIT = {"willing_onsite": True, "willing_to_relocate": True, "city": "Austin"}


@pytest.mark.parametrize("meaning, text", [
    ("willing_onsite", "Can you work on site from mid-2027?"),
    ("willing_onsite", "Are you able to work in our office starting next spring?"),
    ("willing_onsite", "Can you be on site immediately?"),
    ("willing_onsite", "Can you work on site as of Q3?"),
    ("willing_onsite", "Are you able to work in the office from day one?"),
    ("willing_onsite", "Will you be able to work on-site after you graduate?"),
    ("willing_onsite", "Can you work in the office in the New Year?"),
    ("willing_onsite", "Are You Able To Start In Our Office Soon?"),
    ("willing_onsite", "Can you be in our Dublin office before the end of the summer?"),
    ("willing_to_relocate", "Are you willing to relocate within six weeks?"),
    ("willing_to_relocate", "Could you move to Berlin ASAP?"),
    ("willing_to_relocate", "Are you willing to relocate to Berlin next year?"),
])
def test_a_date_or_a_start_is_asked_when_no_fact_proves_it(meaning, text):
    assert limits.judge(Meaning(meaning, polarity="positive"), text, "yes", NO_LIMIT) is None


@pytest.mark.parametrize("meaning, text", [
    ("willing_onsite", "Are you able to work on site?"),
    ("willing_onsite", "Are you able to work from our San Francisco office?"),
    ("willing_onsite", "This role is hybrid. Are you comfortable working in an in-office setting?"),
    ("willing_onsite", "Can you work in-person at our headquarters full time?"),
    ("willing_to_relocate", "Are you willing to relocate to Mumbai?"),
    ("willing_to_relocate", "Are you open to relocating?"),
])
def test_a_plain_question_about_a_place_is_still_answered(meaning, text):
    assert limits.judge(Meaning(meaning, polarity="positive"), text, "yes", NO_LIMIT) == "yes"


# arch: a place must be proven (the job's or the person's, before "office" and its like, after "relocate to"); any
# other name is left over, so that a time needs no list.
@pytest.mark.parametrize("text", [
    "Can you work on site from Ramadan?",
    "Can you work on site from H2?",
    "Are you able to work in our office from Sept?",
    "Can you work in the office from Michaelmas?",
    "Are you able to work from our September office?",
    "Are you able to work in our office after Diwali?",
    "Are you able to work in Leeds?",
])
def test_a_capital_word_is_no_place_until_proven(text):
    assert limits.judge(Meaning("willing_onsite", polarity="positive"), text, "yes", NO_LIMIT) is None


US = NO_LIMIT | {"country_of_residence": "United States"}


@pytest.mark.parametrize("meaning, text, place", [
    ("willing_to_relocate", "Are you currently based in the SF Bay Area? If not, would you be open to relocate?", ""),
    ("willing_to_relocate", "Are you planning to relocate for this position?", ""),
    ("willing_to_relocate", "Do you currently live in, or plan to relocate to, the specified location to meet this "
                            "in-office requirement?", ""),
    ("willing_to_relocate", "This position is based in the United States. Do you currently reside in commutable "
                            "proximity to a Lyft Office located in San Francisco or are you open to relocating?",
     "San Francisco, CA"),
    ("willing_onsite", "Are you able to work in Leeds?", "Leeds, United Kingdom"),  # the job's own place
    ("willing_onsite", "Are you able to work in Austin?", ""),  # the person's
    ("willing_onsite", "Are you able to work from our Leeds office?", ""),  # before "office"
    ("willing_to_relocate", "Are you willing to relocate to Leeds?", ""),  # after "relocate to"
    ("willing_to_relocate", "Could you move to Kuala Lumpur, Malaysia?", ""),
])
def test_a_proven_place_is_answered(meaning, text, place):
    assert limits.judge(Meaning(meaning, polarity="positive"), text, "yes", US, place) == "yes"


# arch: after a comma only a country belongs to the place before it.
@pytest.mark.parametrize("text", ["Are you willing to relocate to Leeds, Sept?",
                                  "Could you move to Berlin, Michaelmas?",
                                  "Are you willing to relocate to Leeds, United Kingdom, H2?"])
def test_a_name_after_a_comma_is_no_part_of_the_place(text):
    assert limits.judge(Meaning("willing_to_relocate", polarity="positive"), text, "yes", NO_LIMIT) is None


@pytest.mark.parametrize("meaning, text", [
    ("willing_to_relocate", "Are you willing to relocate to Leeds, UK?"),
    ("willing_to_relocate", "Could you move to Austin, United States?"),
    ("willing_onsite", "Are you able to work on campus?"),
])
def test_a_country_after_the_comma_and_a_campus_are_answered(meaning, text):
    assert limits.judge(Meaning(meaning, polarity="positive"), text, "yes", NO_LIMIT) == "yes"
