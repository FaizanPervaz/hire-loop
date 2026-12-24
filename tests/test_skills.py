"""Profile facts and skill questions answered without AI."""

import pytest

from hireloop import meanings, profile, skills
from hireloop.types import Field, Job, Locator, Meaning, Option

PROFILE = profile.load("profiles/test.json")
JOB = Job("u", "greenhouse", "acme", "1", "US", "Acme")


def field(label, *options):
    return Field(key="k", label=label, control="select" if options else "text", section="", required=True,
                 options=tuple(Option(o) for o in options), options_complete=True, locators=(), frame=())


def answer(label, *options):
    found = meanings.understand(field(label, *options), "Acme")
    return PROFILE.answer(found, JOB, label, options)


@pytest.mark.parametrize("label, expected", [
    ("Do you have experience with Python?*", "yes"),
    ("Do you have professional experience in PostgreSQL?", "yes"),
    ("Have you got any experience using k8s?", "yes"),
    ("How many years of experience do you have with Python?", "5"),
    ("How many years of TypeScript experience do you have?", "3"),
    ("Years of experience with Node.js", "3"),
])
def test_a_listed_skill_is_answered_free(label, expected):
    assert answer(label).canonical == expected


@pytest.mark.parametrize("label", [
    "Do you have experience with CMS?", "How many years of enterprise sales experience do you have?",
    "Do you have experience with C?", "Do you have experience with Python and Rust?",
    "Do you have experience with Python in a clinical setting?", "How many years of experience do you have with C#?",
])
def test_an_unlisted_skill_is_never_a_no(label):
    assert isinstance(answer(label), profile.MissingFact)


@pytest.mark.parametrize("label", [
    "Do you not have experience with Python?", "Describe your experience with Python",
    "Do you have experience with Python? If not, explain.",
    "Do you have experience working with BPOs?  If so, please summarize your experience in 1-2 sentences.",
])
def test_other_wordings_are_not_skill_questions(label):
    asked = skills.question(label)
    assert asked is None or skills.find(PROFILE.skills, asked[1]) is None


@pytest.mark.parametrize("options, expected", [
    (("0-2 years", "3-5 years", "6+ years"), "3-5 years"),
    (("Less than 3", "5+"), "5+"),
    (("3-5", "5-7"), None),
    (("A little", "A lot"), None),
])
def test_years_pick_the_one_range_that_holds_them(options, expected):
    assert skills.years_option(list(options), 5) == expected


@pytest.mark.parametrize("options, expected", [
    (("Company website", "LinkedIn", "Other"), "LinkedIn"),
    (("Social media", "Other"), "Social media"),
    (("Social media (many)", "Referral", "Other"), "Other"),
    (("Referral", "Company website"), None),
])
def test_how_heard_takes_a_true_offered_answer_else_other(options, expected):
    found = PROFILE.answer(Meaning("how_heard"), JOB, "How did you hear about us?", options)
    assert getattr(found, "text", None) == expected


@pytest.mark.parametrize("options, expected", [
    (("Example State University", "Other"), "Example State University"),
    (("Another University", "Other / not listed"), "Other / not listed"),
    (("Another University", "Other University"), None),
])
def test_school_falls_back_only_to_an_exact_not_listed(options, expected):
    found = PROFILE.answer(Meaning("school"), JOB, "School", options)
    assert getattr(found, "text", None) == expected


@pytest.mark.parametrize("meaning, expected", [
    (Meaning("degree"), "Bachelor's Degree"), (Meaning("field_of_study"), "Computer Science"),
    (Meaning("graduation_year"), "2021"), (Meaning("languages"), "English"), (Meaning("start_date"), "Two weeks"),
    (Meaning("willing_to_relocate", polarity="positive"), "yes"),
    (Meaning("willing_onsite", polarity="positive"), "yes"),
    (Meaning("security_clearance", polarity="positive"), "no"),
    (Meaning("citizenship", "US", polarity="positive"), "yes"),
    (Meaning("citizenship", "CA", polarity="positive"), "no"),
])
def test_each_new_fact(meaning, expected):
    assert PROFILE.answer(meaning, JOB).canonical == expected


def test_citizenship_of_an_unnamed_country_has_no_answer():
    assert isinstance(PROFILE.answer(Meaning("citizenship", "JOB", polarity="positive"), JOB), profile.MissingFact)


@pytest.mark.parametrize("label, ok", [
    ("Do you hold an active security clearance?", True),
    ("Are you eligible to obtain a security clearance?", False),
    ("Are you able to get a clearance?", False),
])
def test_the_guard_refuses_clearance_eligibility(label, ok):
    proposed = Meaning("security_clearance", polarity="positive")
    assert (meanings.guard(field(label, "Yes", "No"), proposed) == proposed) is ok


def education(label, ident, section=""):
    at = (Locator("id", ident),)
    return Field(key="k", label=label, control="text", section=section, required=True, options=(),
                 options_complete=True, locators=at, frame=())


@pytest.mark.parametrize("label, ident, section, expected", [
    ("Start date month*", "start-month--0", "", "September"), ("Start date year", "start-year--0", "", "2017"),
    ("End date month", "x", "Education", "June"), ("End date year", "end-year--1", "", "2021"),
    ("School", "school--0", "", "Example State University"), ("Degree", "degree--0", "", "Bachelor's Degree"),
    ("Discipline", "discipline--0", "", "Computer Science"),
])
def test_education_fields_are_answered(label, ident, section, expected):
    f = education(label, ident, section)
    assert PROFILE.answer(meanings.understand(f, "Acme"), JOB, label).text == expected


def test_a_job_entrys_dates_are_not_taken_for_education():
    f = education("Start date month", "start-date-month-0", "Employment")
    assert meanings.understand(f, "Acme").meaning == "current_start_month"


@pytest.mark.parametrize("options, expected", [
    (("He/him", "She/her", "They/them"), "They/them"), (("They/Them/Theirs", "Other"), "They/Them/Theirs"),
    (("He/him", "She/her"), None),
])
def test_pronouns(options, expected):
    found = PROFILE.answer(Meaning("pronouns"), JOB, "Pronouns", options)
    assert getattr(found, "text", None) == expected


@pytest.mark.parametrize("label, expected", [
    ("Do you currently live in San Francisco or are you willing to relocate?", "yes"),
    ("Are you currently based in New York or willing to relocate to New York?", "yes"),
    ("Do you live in the US or are you open to relocating?", "yes"),
    ("Are you currently located in Dublin, Ireland or willing to relocate?", None),
    ("Do you live in Austin or are you willing to relocate at your own expense?", None),
    ("Do you not live in Austin or are you willing to relocate?", None),
])
def test_live_in_or_relocate(label, expected):
    found = meanings.understand(field(label, "Yes", "No"), "Acme")
    answered = None if found == meanings.UNKNOWN else PROFILE.answer(found, JOB, label, ("Yes", "No"))
    assert getattr(answered, "canonical", None) == expected


@pytest.mark.parametrize("label, ident, expected", [
    ("Company name*", "company-name-0", "Northwind Example Labs"), ("Title*", "title-0", "Software Engineer"),
    ("Start date month*", "start-date-month-0", "March"), ("Start date year*", "start-date-year-0", "2022"),
    ("Current role", "current-role-0_1", "Yes"),
])
def test_the_current_job_block_is_answered_by_its_ids(label, ident, expected):
    f = education(label, ident, "Apply for this job")
    assert PROFILE.answer(meanings.understand(f, "Acme"), JOB, label).text == expected


@pytest.mark.parametrize("label, ident", [("Company name*", "company-name-1"), ("Title*", "question_5"),
                                          ("End date month*", "end-date-month-0")])
def test_an_older_job_or_an_end_date_is_not_answered(label, ident):
    assert meanings.understand(education(label, ident), "Acme") == meanings.UNKNOWN


@pytest.mark.parametrize("label, expected", [
    ("Do you live in Mexico?", "no"), ("Do you currently reside in the US?", "yes"),
    ("Are you currently located in Canada?", "no"),
])
def test_do_you_live_in_a_country_follows_the_profile_country(label, expected):
    assert answer(label, "Yes", "No").canonical == expected


@pytest.mark.parametrize("options, expected", [
    ((), "San Francisco, California"), (("London", "San Francisco, CA"), "San Francisco, CA"),
    (("London", "Remote"), None),
])
def test_work_location_is_offered_word_for_word(options, expected):
    found = PROFILE.answer(Meaning("work_location"), JOB, "Work location", options)
    assert getattr(found, "text", None) == expected


@pytest.mark.parametrize("options, held, chosen", [
    (("Within 2 weeks", "Within 1 month", "Later"), "Two weeks", "Within 2 weeks"),
    (("Within 2 weeks", "Within 1 month", "Later"), "3 weeks", "Within 1 month"),
    (("Within 2 weeks", "Within 1 month", "Later"), "3 months", None),
    (("Immediately", "2 weeks", "1 month"), "Two weeks", "2 weeks"),
    (("1-2 weeks", "2-4 weeks"), "Two weeks", None),
    (("Within 2 weeks",), "after my thesis", None),
    (("Yes", "No"), "Two weeks", None),
])
def test_a_notice_period_picks_the_one_time_span_that_holds_it(options, held, chosen):
    assert skills.duration_option(list(options), held) == chosen
