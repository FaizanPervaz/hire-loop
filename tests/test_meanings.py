"""Meaning rules and the do-not-reuse guard."""

import pytest

from hireloop.meanings import KINDS, REQUIRED, UNKNOWN, guard, understand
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


def test_every_legal_meaning_has_required_words():
    assert set(REQUIRED) == {n for n, kind in KINDS.items() if kind == "legal"} | {"privacy_ack", "truth_certification"}


def yes_no(meaning, country=None, when=None, employer=None):
    return Meaning(meaning, country, when, "positive", employer)


@pytest.mark.parametrize("label,proposed", [
    # arch review: nothing in the question supports the meaning
    ("Are you willing to relocate?", auth()),
    ("Have you been convicted of a felony?", auth()),
    ("Are you unauthorized to work in the country of this job?", auth()),
    ("Do you hold a valid work visa?", sponsor()),
    ("Have you ever been refused a visa?", sponsor()),
    ("Are you at least 21 years of age?", yes_no("at_least_18")),
    ("Are you a government official?", yes_no("noncompete", employer="other")),
    # QA: the question is reversed
    ("Can you work in the US without sponsorship?", sponsor("US")),
    ("Are you ineligible to work in the US?", auth("US")),
    ("Do you lack authorization to work in the US?", auth("US")),
    ("Do you lack the right to work in the US?", auth("US")),
    ("Are you barred from the right to work in the US?", auth("US")),
    ("Are you authorized to work in Türkiye?", auth()),
    ("Are you authorized to work in America or Canada?", auth("CA")),
    ("are you authorized to work in the us or canada?", auth("CA")),
])
def test_guard_needs_support_in_the_question(label, proposed):
    assert guard(field(label), proposed) == UNKNOWN


def test_required_words_come_from_the_label_not_the_help():
    f = field("Are you willing to relocate?", help="You must be authorized to work.")
    assert guard(f, auth()) == UNKNOWN


@pytest.mark.parametrize("label", [
    "are you authorized to work in the us?", "Are you authorized to work in America?",
])
def test_lower_case_us_and_america_are_the_us(label):
    assert guard(field(label), auth("US")) == auth("US")
    assert guard(field(label), auth("JOB")) == UNKNOWN


def test_lower_case_us_is_read_by_the_rules():
    assert read("Are you authorized to work in the us?") == auth("US")


def test_a_reversed_sponsorship_question_passes_only_as_negative():
    negative = Meaning("needs_sponsorship", "US", "now_or_future", "negative", "this")
    assert guard(field("Can you work in the US without sponsorship?"), negative) == negative


def test_a_third_option_does_not_hide_a_missing_polarity():
    f = field("Are you at least 18?", options=(Option("Yes"), Option("No"), Option("Prefer not to say")))
    assert guard(f, Meaning("at_least_18")) == UNKNOWN


@pytest.mark.parametrize("label", [
    "Are you unable to work in the US?",
    "Is it true that you cannot legally work in the US?",
    "Are you not yet permitted to work in the US?",
    "Aren't you eligible to work in the US?",
    "Are you a non-eligible person for work in the US, with no right to it?",
    "Are you authorized to work in the US only with a permit, without which you may not?",
    "Are you authorized to work in the US without restriction?",
    "Are you eligible to work in the US unless a visa is granted?",
    "Can you work in the US? Answer yes if you are able, except with a permit.",
    "Have you ever been denied the right to work in the US?",
    "Has your authorization to work in the US been revoked?",
    "Are you barred from being able to work in the US?",
])
def test_a_reversed_or_doubtful_authorization_question_is_never_positive(label):
    assert guard(field(label), auth("US")) == UNKNOWN


@pytest.mark.parametrize("label", [
    "Can you work in the US without any visa sponsorship?",
    "Is sponsorship something you will not require?",
    "Are you able to do this job with no sponsorship?",
    "Will you require sponsorship? Answer no unless you do.",
    "Do you lack a need for sponsorship?",
])
def test_a_reversed_sponsorship_question_is_never_positive(label):
    assert guard(field(label), sponsor()) == UNKNOWN


@pytest.mark.parametrize("label", [
    "Are you authorized to work in the US without restriction?",
    "Are you unable to work in the US without sponsorship?",
    "Are you not unable to work in the US?",
    "Are you eligible to work in the US unless stated?",
])
def test_a_double_or_doubtful_negative_is_not_negative_either(label):
    for proposed in (auth("US"), sponsor("US")):
        negative = Meaning(proposed.meaning, "US", proposed.when, "negative", proposed.employer)
        assert guard(field(label), negative) == UNKNOWN


def test_one_clear_negation_passes_as_negative_and_the_combined_question_stays_positive():
    negative = Meaning("work_authorized", "US", "now", "negative", None)
    assert guard(field("Are you not legally able to work in the US?"), negative) == negative
    combined = field("Are you authorized to work in the US without sponsorship?")
    assert guard(combined, without("US")) == without("US")


def test_guard_refuses_work_authorized_on_an_authorization_question_about_a_visa():
    assert guard(field("Are you authorized to work in the US on a visa?"), auth("US")) == UNKNOWN


def test_guard_refuses_an_empty_label_for_a_meaning_that_needs_no_words():
    assert guard(field("  "), Meaning("email")) == UNKNOWN


@pytest.mark.parametrize("label", [
    "Are you able to work from our office three days a week?",
    "Are you able to work weekends?",
    "Is this the right work schedule for you?",
])
def test_an_office_question_is_not_work_authorization(label):
    assert guard(field(label), auth()) == UNKNOWN


@pytest.mark.parametrize("label", [
    "Salary expectation (USD per year) *", "Salary expectations (gross, annual)", "Compensation expectation ($/year)",
    "Salary expectation (EUR, gross per month)",
])
def test_a_unit_in_brackets_is_not_another_question(label):
    assert understand(Field(key="k", label=label, control="text"), "Acme").meaning == "salary_expectation"


@pytest.mark.parametrize("label", ["Salary expectation (at your last job)", "Salary expectation (not required)",
                                   "Are you authorized to work (per the job posting)?"])
def test_any_other_bracket_still_counts(label):
    assert understand(Field(key="k", label=label, control="text"), "Acme").meaning == "unknown"


@pytest.mark.parametrize("label", [
    "Are you authorized to work in the US (in a year)?", "Are you authorized to work in the US (per year)?",
    "Will you need visa sponsorship to work in the US (in a year)?", "Are you willing to relocate (in a month)?",
])
def test_a_bracket_that_says_when_is_never_put_aside(label):
    options = (Option("Yes"), Option("No"))
    field = Field(key=normalise(label, ""), label=label, control="radio", required=True, options=options)
    assert understand(field, "").meaning == "unknown"
