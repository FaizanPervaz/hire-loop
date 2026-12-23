"""Meaning rules and the do-not-reuse guard."""

import pytest

from hireloop.meanings import KINDS, UNKNOWN, guard, understand
from hireloop.text import normalise
from hireloop.types import Field, Meaning, Option


def field(label, **kw):
    return Field(key=normalise(label, "acme"), label=label, control="combobox", **kw)


def read(label, **kw):
    return understand(field(label, **kw), "acme")


def auth(country="JOB", when="now"):
    return Meaning("work_authorized", country, when, "positive", None)


def sponsor(country="JOB", when="now_or_future"):
    return Meaning("needs_sponsorship", country, when, "positive", "this")


def without(country="JOB", when="now"):
    return Meaning("authorized_without_sponsorship", country, when, "positive", "this")


@pytest.mark.parametrize("label,expected", [
    ("Are you authorized to work in the US?", auth("US")),
    ("Do you have the legal right to work in the United States?", auth("US")),
    ("Are you legally authorized to work in the United States?*", auth("US")),
    ("Are you legally entitled to work in Canada?", auth("CA")),
    ("Are you currently eligible to work in the U.K.?", auth("GB")),
    ("Are you authorized to work in the country in which this job is located?", auth()),
    ("Are you legally authorized to work?", auth()),
    ("Are you authorized to work in the location(s) you selected in your previous response?", None),
    ("Will you now or in the future require sponsorship for employment visa status (e.g. H-1B visa status)?", sponsor()),
    ("Do you require visa sponsorship?", sponsor()),
    ("Will you require sponsorship in the future to work in the United States?", sponsor("US", "future")),
    ("Do you currently require visa sponsorship?", sponsor(when="now")),
    ("Will you require Acme to sponsor you for a work permit now or in the future?", sponsor()),
    ("Are you authorized to work in the US without sponsorship?", without("US")),
    ("Are you legally authorized to work in the United States without the need for visa sponsorship now or in the future?",
     without("US", "now_or_future")),
])
def test_legal_wordings(label, expected):
    assert read(label) == (expected or UNKNOWN)


def test_selected_country_needs_its_context():
    label = "Are you authorized to work in the location(s) you selected in your previous response?"
    assert read(label, context="countries you anticipate working in") == auth("SELECTED")


@pytest.mark.parametrize("label", [
    "Are you authorized to work in the US and Canada?",
    "Are you authorized to work in the EU?",
    "Are you authorized to work in London?",
    "Are you authorized to work in the US? If not, will you require sponsorship?",
    "Are you not authorized to work in the United States?",
    "Aren’t you authorized to work in the United States?",
    "Are you able to work from our office?",
    "Are you authorized to export controlled technology?",
    "Which visa sponsorship have you held before?",
    "Work authorization",
    "",
])
def test_no_single_meaning_is_unknown(label):
    assert read(label) == UNKNOWN


@pytest.mark.parametrize("label,name", [
    ("First Name", "first_name"),
    ("Legal First Name*", "first_name"),
    ("Last Name", "last_name"),
    ("Email", "email"),
    ("Phone", "phone"),
    ("Resume/CV", "resume"),
    ("LinkedIn Profile", "linkedin"),
    ("How did you hear about this job?", "how_heard"),
    ("Have you ever been employed by Acme?", "prior_employment"),
    ("Why do you want to work at Acme?", "why_company"),
])
def test_common_wordings(label, name):
    assert read(label).meaning == name
    assert name in KINDS


def test_legal_first_name_is_contact_not_legal():
    assert KINDS[read("Legal first name").meaning] == "contact"


def test_normalise_keeps_the_company_token_and_drops_markers():
    assert normalise("Have you used Acme&#39;s app?  (required)", "acme") == "have you used {company} s app"
    assert normalise("Why Acme? *", "acme") == "why {company}"
    assert normalise("Acmeology degree", "acme") == "acmeology degree"


GUARD_REFUSES = [
    ("sponsorship text as work_authorized", "Will you require sponsorship to work in the US?", auth("US")),
    ("visa text as work_authorized", "Do you hold a visa to work in the US?", auth("US")),
    ("no sponsorship word as needs_sponsorship", "Are you authorized to work in the US?", sponsor("US")),
    ("no sponsorship word as combined", "Are you authorized to work in the US?", without("US")),
    ("another country", "Are you legally entitled to work in Canada?", auth("US")),
    ("named country but JOB", "Are you legally entitled to work in Canada?", auth("JOB")),
    ("two countries", "Are you authorized to work in the US or Canada?", auth("US")),
    ("region", "Are you authorized to work in the European Union?", auth("JOB")),
    ("selected without context", "Are you authorized to work in the country you selected?", auth("SELECTED")),
    ("negation as positive", "Are you unable to work in the US?", auth("US")),
    ("negative without negation", "Are you authorized to work in the US?",
     Meaning("work_authorized", "US", "now", "negative", None)),
    ("no country", "Are you authorized to work?", auth(None)),
    ("no when", "Are you authorized to work?", auth(when=None)),
    ("no polarity", "Are you authorized to work?", Meaning("work_authorized", "JOB", "now", None, None)),
    ("not in the list", "Are you authorized to work?", Meaning("invented", "JOB", "now", "positive", None)),
    ("empty text", "", auth()),
]


@pytest.mark.parametrize("why,label,proposed", GUARD_REFUSES, ids=[g[0] for g in GUARD_REFUSES])
def test_guard_refuses(why, label, proposed):
    assert guard(field(label), proposed) == UNKNOWN


def test_guard_reads_the_help_text_of_legal_questions():
    assert guard(field("Are you authorized to work?", help="Answer for Canada."), auth()) == UNKNOWN


def test_guard_passes_a_right_proposal_and_does_not_read_us_in_tell_us():
    assert guard(field("Are you authorized to work in the US?"), auth("US")) == auth("US")
    heard = Meaning("how_heard")
    assert guard(field("Tell us how you heard about us"), heard) == heard
    notice = Meaning("noncompete", None, None, "positive", "other")
    assert guard(field("Are you bound by a non-compete?"), notice) == notice


def test_guard_off_shows_what_the_guard_catches():
    f = field("Are you authorized to work?", help="Answer for Canada.")
    assert understand(f, "acme", guarded=False) == auth()
    assert understand(f, "acme") == UNKNOWN


def test_guard_refuses_sponsorship_inside_an_authorization_question():
    f = field("Are you authorized to work in the US with employer sponsorship?")
    assert guard(f, sponsor("US")) == UNKNOWN


def test_guard_refuses_a_yes_no_legal_answer_without_polarity():
    options = (Option("Yes"), Option("No"))
    f = field("Are you at least 18 years old?", options=options)
    assert guard(f, Meaning("at_least_18")) == UNKNOWN
    assert guard(f, Meaning("at_least_18", polarity="positive")).meaning == "at_least_18"


def test_two_fitting_meanings_are_unknown(monkeypatch):
    monkeypatch.setattr("hireloop.meanings.propose", lambda f, c: [Meaning("phone"), Meaning("email")])
    assert read("Phone or email") == UNKNOWN


def test_a_rule_that_reads_two_countries_proposes_nothing():
    f = field("Are you authorized to work in the US without sponsorship in Canada?")
    assert understand(f, "acme", guarded=False) == UNKNOWN


@pytest.mark.parametrize("label,expected", [
    ("Are you legally authorised to work full-time in the country where this job is based?", auth()),
    ("Are you authorized to work lawfully in the United States for Acme?", auth("US")),
    ("Do you now, or will you in the future, require immigration sponsorship to work at Acme?", sponsor()),
    ("Will you now or in the future require company sponsorship to retain or extend your work authorization "
     "in the country where the job is located?", sponsor()),
    ("Will you require Acme's sponsorship to continue or extend your work authorization status?", sponsor()),
    ("Have you previously been employed at Acme for any length of time?",
     Meaning("prior_employment", None, "past", "positive", "this")),
    ("Do you currently or have you previously worked for Acme?",
     Meaning("prior_employment", None, "past", "positive", "this")),
    ("Do you live in Mexico?", Meaning("country_of_residence", "MX", None, "positive", None)),
    ("How did you hear about this role? (Please select all that apply)", Meaning("how_heard")),
    ("Most Recent Employer", Meaning("current_company")),
])
def test_wordings_seen_in_the_tuning_set(label, expected):
    assert read(label) == expected


def test_now_and_future_said_apart_is_not_read_as_future_only():
    assert read("Do you currently require visa sponsorship in the future?").when == "now_or_future"


@pytest.mark.parametrize("label,proposed", [
    ("Will you require sponsorship in the future?", sponsor(when="now")),
    ("Will you require visa sponsorship?", sponsor(when="now")),
    ("Do you currently require visa sponsorship?", sponsor(when="now_or_future")),
    ("Will you be authorized to work in the future?", auth(when="now")),
    ("Are you legally authorized to work?", auth("US")),
    ("Are you authorized to work in the location(s) you selected?", auth("JOB")),
    ("Are you authorized to work in Norway?", auth("JOB")),
    ("Are you authorized to work in Nigeria?", auth("JOB")),
    ("Are you authorized to work for any employer?", auth()),
], ids=["later not now", "bare sponsorship not now", "now not both", "future auth", "unnamed country",
        "selection read as job", "unlisted country", "another unlisted country", "any employer"])
def test_guard_refuses_a_proposal_the_text_does_not_support(label, proposed):
    assert guard(field(label, context="countries you anticipate working in"), proposed) == UNKNOWN


def test_guard_refuses_selected_when_the_text_selects_nothing():
    f = field("Are you authorized to work?", context="an earlier question")
    assert guard(f, auth("SELECTED")) == UNKNOWN


def test_guard_accepts_any_employer_as_the_combined_question():
    f = field("Are you authorized to work for any employer in the United States?")
    assert guard(f, without("US")) == without("US")


def test_guard_refuses_needs_sponsorship_on_text_that_never_mentions_it():
    assert guard(field("Do you need help relocating?"), sponsor()) == UNKNOWN


def test_guard_refuses_a_polarity_that_is_neither_value():
    odd = Meaning("at_least_18", polarity="maybe")
    assert guard(field("Are you at least 18?"), odd) == UNKNOWN
