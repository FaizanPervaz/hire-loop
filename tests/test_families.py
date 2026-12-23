"""Plain rules by family: ordinary wordings cost no AI call; flipped or bundled ones stay unknown."""

import subprocess
import sys
from pathlib import Path

import pytest

from hireloop import meanings
from hireloop.meanings import UNKNOWN, guard, understand
from hireloop.text import normalise
from hireloop.types import Field, Meaning

ROOT = Path(__file__).resolve().parents[1]


def read(label):
    return understand(Field(key=normalise(label, "acme"), label=label, control="combobox"), "acme")


CASES = {
    "privacy_ack": [
        "Acme Candidate Privacy Policy",
        "Please review and acknowledge Acme's Candidate Privacy Policy (acme.com/candidate-privacy-notice/).",
        "Please review and acknowledge the specific Acme Applicant Privacy Policy applicable to the country where "
        "you are applying.",
        "Please review the linked document (Candidate Privacy Policy) and acknowledge that you have read it:",
        "I understand my application will be processed in accordance with Acme's Candidate Privacy Policy.",
    ],
    "truth_certification": ["I certify that the information provided in this application is true and correct to the "
                            "best of my knowledge. I understand that any false statements may result in rejection."],
    "prior_employment": [
        "Are you currently or have you ever worked for Acme in any capacity? This could include, but is not limited "
        "to, a full-time employee or intern.",
        "Have you ever worked for Acme before, as an employee or a contractor/consultant?",
        "Have you previously worked at or consulted for Acme?",
        "Have you ever been employed by Acme or an Acme affiliate?",
        "Have you ever worked for Acme as an employee, intern or contractor? Note that false answers disqualify.",
        "Are you currently, or have you previously, worked for Acme?",
    ],
    "prior_interview": ["Have you ever interviewed at Acme before?"],
    "willing_to_relocate": [
        "Are you open to relocation for this role?", "Are you planning to relocate for this position? (Required)",
        "Are you currently based in or willing to relocate to the Bay Area for this position?",
        "Do you currently live in, or plan to relocate to, the specified location to meet this requirement?",
    ],
    "willing_onsite": [
        "Are you open to working in-person in one of our offices 25% of the time?",
        "I acknowledge that this is a hybrid role and agree to work three days per week in the office.",
    ],
    "start_date": ["When is the earliest you would want to start working with us?",
                   "What is your earliest possible starting date?(Required)"],
    "salary_expectation": ["Please mention your salary expectation (gross / year) (Required) (Private)"],
    "additional_info": ["Additional Information"],
    "work_location": ["From where do you intend to work?", "In what cities are you available to work?"],
    "how_heard": ["How did you hear about Acme?", "Where have you learned about Acme? Select all that apply.",
                  "How did you first learn about Acme as an employer?", "How did you initially hear about this job?"],
    "product_user": ["Have you used Acme?"],
    "current_company": ["Who is your current or previous employer?",
                        "Please provide the name of your current (or most recent) company"],
    "current_title": ["What is your current or previous job title?"],
    "years_experience": ["How many years of professional experience do you have?"],
    "address": ['What is the address from which you plan on working? If you would need to relocate, type "relocating".'],
    "state": ["Which state or province do you currently live in?"],
    "preferred_name": ["What's the name you'd prefer us to use throughout the interview process?",
                       "[Optional] Preferred Full Name (The name that you would like to be referred to as.)"],
    "country_of_residence": ["Please choose the country in which you are located."],
    "other_links": ["Would you like to include your LinkedIn profile, personal website or blog?", "Other Links",
                    "Portfolio Link", "Twitter"],
    "contact_preference": ["How should we communicate with you?"],
    "gender": ["Gender:"], "race_ethnicity": ["Race:"], "veteran_status": ["Veteran Status:"],
    "pronouns": ["[Optional] Pronouns - how should we refer to you in the third person?",
                 "What are your preferred gender pronouns? (She/Her/Hers; He/Him/His)",
                 "Please share your gender pronouns."],
    "accommodation": ["Please describe any need for a reasonable accommodation for this hiring process."],
    "at_least_18": ["Are you at least 18 years of age?"],
    "needs_sponsorship": [
        "Will you now (or in the future) require visa sponsorship in order to work in the country where this role "
        "is located?",
        "Do you now, or will you in the future, require immigration sponsorship for work authorization to work in "
        "this location?",
        "Will you now or in the future require sponsorship for a visa to remain in your current location?",
    ],
    "authorized_without_sponsorship": [
        "Are you currently authorized to work for any employer in the country outlined for this role?"],
}


@pytest.mark.parametrize("name,label", [(n, label) for n, labels in CASES.items() for label in labels])
def test_family_wordings(name, label):
    assert read(label).meaning == name


@pytest.mark.parametrize("label", [
    "Please acknowledge the Candidate Privacy Policy and the Arbitration Agreement.",
    "Please confirm receipt of the above linked Global Data Privacy Notice and US Arbitration Agreement.",
    "I certify that the information is true and I agree to arbitration.",
    "I certify that the information provided in this application is true and correct. I understand that I agree to "
    "binding arbitration.",
    "I understand my application will be processed in accordance with the Privacy Policy and I agree to receive "
    "marketing messages.",
    "Candidate AI Usage Attestation: I will not use an AI note taker",
    "Are you unwilling to relocate?",
    "Are you not at least 18 years of age?",
    "Have you never worked for Acme?",
    "Are you not open to working in-person in one of our offices?",
    "Are you fluent in the Dutch Language?",
    "Do you have CMS experience?",
])
def test_flipped_bundled_or_own_questions_stay_unknown(label):
    assert read(label) == UNKNOWN


@pytest.mark.parametrize("label", [
    "I certify that the information provided in this application is true and correct. I understand that my data "
    "will be shared with partners.",
    "I certify that the information provided in this application is true and correct. I understand that false "
    "statements are fine and I consent to a background check.",
    "Have you ever worked for Acme? Note that you must also answer yes if you worked for a competitor.",
    "Are you currently based in or willing to relocate to London at your own expense?",
    "Are you currently based in or willing to relocate to London and are you authorized to work there?",
    "Do you currently live in or plan to relocate to Berlin without relocation support?",
    "Please acknowledge the Candidate Privacy Policy (see acme.com and accept the arbitration terms).",
])
def test_a_second_question_hidden_in_the_label_stays_unknown(label):
    assert read(label) == UNKNOWN


_AUTH_TOO = " and are you authorized to work there?"


@pytest.mark.parametrize("label", [
    "What is the address from which you plan on working?",
    "What's the name you'd prefer us to use",
    "Preferred Name (The name that you would like to be referred to as)",
    "Would you like to include your LinkedIn profile, personal website or blog",
    "Please describe any need for a reasonable accommodation",
    "Your pronouns (she/her/hers)",
    "Would you like to stay up to date with Acme content",
    "Are you willing to relocate to London",
    "Do you currently live in or plan to relocate to Berlin",
])
def test_a_second_question_appended_to_a_family_wording_stays_unknown(label):
    assert read(label + _AUTH_TOO) == UNKNOWN


@pytest.mark.parametrize("label", [
    "I certify that the information provided in this application is true and correct. I understand that false "
    "statements may lead to dismissal and release the employer from any liability.",
    "Is your work authorization not limited to one employer?",
    "Are you currently based in or willing to relocate to London within two weeks?",
])
def test_a_release_a_reversal_or_a_condition_stays_unknown(label):
    assert read(label) == UNKNOWN


def test_a_long_label_that_fails_late_is_read_quickly():
    code = ("from hireloop.meanings import understand\nfrom hireloop.types import Field\n"
            "tail = 'This could include, but is not limited to, ' + 'full time employment internships ' * 12\n"
            "label = 'Have you ever worked for Acme? ' + tail + '(at Acme).'\n"
            "understand(Field('k', label, 'combobox'), 'acme')\n"
            "understand(Field('k', 'Are you willing to relocate to ' + 'somewhere far ' * 30 + '?!', 'combobox'), 'acme')")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=20, cwd=ROOT)


_PINTEREST = "By checking this box, I consent to Acme collecting, storing and processing my responses as personal data."


def _box(label, name):
    field = Field(key=normalise(label, "acme"), label=label, control="checkbox")
    return guard(field, Meaning(name, polarity="positive")).meaning


@pytest.mark.parametrize("name,label", [
    ("privacy_ack", _PINTEREST),
    ("privacy_ack", "I have read the Privacy Policy."),
    ("truth_certification", "I certify that the information I have given is true, accurate and complete."),
])
def test_a_privacy_or_truth_box_may_be_read_by_the_ai(name, label):
    assert _box(label, name) == name


@pytest.mark.parametrize("extra", [
    "I agree to binding arbitration.", "I waive my right to sue.", "I consent to a background check.",
    "I consent to a credit check.", "I accept a non-compete.", "Send me marketing.", "Send me promotional offers.",
    "Send me messages.", "Send me texts.", "Contact me by SMS.", "Share my data with partners.",
    "Disclose it to third parties.", "Add me to the talent community.", "Tell me about future opportunities.",
    "An AI tool may assess me.", "The interview may be recorded.",
])
def test_a_box_that_also_asks_for_something_else_is_refused(extra):
    assert _box(f"I have read the Privacy Policy. {extra}", "privacy_ack") == "unknown"
    assert _box(f"I certify that this information is true. {extra}", "truth_certification") == "unknown"


@pytest.mark.parametrize("name,label", [
    ("privacy_ack", "I agree"), ("privacy_ack", "I consent to the terms."),
    ("truth_certification", "I certify that I have read this."), ("truth_certification", ""),
])
def test_a_box_without_words_for_it_is_refused(name, label):
    assert _box(label, name) == "unknown"


def test_help_text_can_refuse_a_box_but_never_support_it():
    field = Field(key="k", label="Privacy Policy", control="checkbox", help="You also agree to arbitration.")
    assert guard(field, Meaning("privacy_ack")) == UNKNOWN


@pytest.mark.parametrize("name,label", [
    ("work_authorized", "Are you currently legally authorized to work in the country in which this job is based?"),
    ("needs_sponsorship", "Will you now or in the future require Acme to commence (sponsor) an immigration case in "
                          "order to employ you?"),
    ("needs_sponsorship", "Will you now or in the future require Acme to sponsor an immigration case?"),
])
def test_more_work_status_wordings(name, label):
    assert read(label).meaning == name


@pytest.mark.parametrize("label", [
    "Processing of personal data",
    "By selecting I agree, I understand that the information I have provided as part of this job application will "
    "be processed in accordance with Acme's Candidate Privacy Policy.",
    "By clicking the acknowledge button you acknowledge that Acme processes data in accordance with the Acme "
    "Applicant Privacy Policy.",
    "Do you consent to Acme processing your personal information for the purpose of assessing your candidacy for "
    "this position in accordance with Acme's Applicant Privacy Policy?",
])
def test_more_privacy_wordings(label):
    assert read(label).meaning == "privacy_ack"


@pytest.mark.parametrize("name,label", [
    ("languages", "Please select all the languages you speak fluently."),
    ("noncompete", "Are you currently subject to any non-compete or non-solicitation agreement that would impact your "
                   "ability to work at Acme or prevent you from accepting a job offer from Acme?"),
    ("noncompete", "Are you subject to any employment agreements and/or post-employment restrictions with your "
                   "current employer or a past employer?"),
    ("prior_employment", "Have you been employed or otherwise engaged by an Acme entity in the past? (Previous "
                         "independent contractors select yes)"),
    ("prior_employment", "Have you been employed by Acme or any subsidiary, affiliate or business unit of Acme in "
                         "the past, whether on a full-time or part-time basis?"),
    ("prior_employment", "Do you currently or have you previously worked at Acme or a company acquired by Acme as an "
                         "employee, contractor, consultant or temp?"),
    ("willing_to_relocate", "Do you currently live in or plan to relocate to the specified location to meet this "
                            "in-office requirement?"),
    ("willing_to_relocate", "The person in this role is required to live within 50 miles commuting distance of the "
                            "office where the role is listed. Are you currently based within 50 miles of the job "
                            "location or able to relocate there before your start date?"),
])
def test_wordings_that_block_forms(name, label):
    assert read(label).meaning == name


@pytest.mark.parametrize("label", [
    "Are you not subject to any non-compete agreement?",
    "Are you free of any non-compete agreement?",
    "Are you fluent in the Dutch language?",
    "Do you speak Spanish fluently?",
])
def test_these_stay_unknown(label):
    assert read(label) == UNKNOWN


def test_the_job_offer_phrase_is_ignored_only_for_a_non_compete():
    label = "Is there anything about your work authorization that would delay or prevent you from accepting a job offer?"
    field = Field(key="k", label=label, control="combobox")
    assert guard(field, Meaning("work_authorized", "JOB", "now", "positive")) == UNKNOWN


@pytest.mark.parametrize("name,label", [
    ("work_location", "Please select the country or countries you anticipate working in for the role in which you "
                      "are applying."),
    ("work_location", "We tend to open our vacancies across multiple locations. Please select the location you are "
                      "open to working in."),
    ("authorized_countries", "In what countries do you have the unrestricted right to work?"),
])
def test_work_location_wordings(name, label):
    assert read(label).meaning == name


@pytest.mark.parametrize("label", [
    "I certify that I have read the information above.",
    "I agree to complete the assessment.",
])
def test_a_truth_box_needs_both_a_truth_word_and_what_is_true(label):
    assert _box(label, "truth_certification") == "unknown"


def test_a_relocation_place_cannot_carry_a_second_promise():
    assert read("Are you currently based in or willing to relocate to London and sign a bond?") == UNKNOWN


def test_two_rules_that_agree_are_one_reading(monkeypatch):
    twice = [Meaning("email"), Meaning("email")]
    monkeypatch.setattr(meanings, "propose", lambda field, company: twice)
    assert read("Email").meaning == "email"


def test_a_whole_label_rule_wins_over_a_skill_reading(monkeypatch):
    both = [Meaning("years_experience"), Meaning("skill_years")]
    monkeypatch.setattr(meanings, "propose", lambda field, company: both)
    assert read("How many years of professional experience do you have?").meaning == "years_experience"


@pytest.mark.parametrize("label", [
    "Are you willing to relocate to London within two weeks?",
    "Are you willing to relocate to London and sign a bond?",
    "Are you willing to relocate to London within 3 months?",
])
def test_the_guard_refuses_a_relocation_with_a_time_limit_or_a_second_promise(label):
    assert guard(Field(key="k", label=label, control="combobox"),
                 Meaning("willing_to_relocate", polarity="positive")) == UNKNOWN


def test_willing_and_able_is_one_promise():
    field = Field(key="k", label="Are you willing and able to relocate?", control="combobox")
    assert guard(field, Meaning("willing_to_relocate", polarity="positive")) != UNKNOWN


@pytest.mark.parametrize("label", [
    "Are you legally work authorized to work in the US?",
    "Are you legally work authorized in the United States?",
    "Are you work authorized to work in the US?",
])
def test_work_authorized_said_as_work_authorized(label):
    got = read(label)
    assert (got.meaning, got.country, got.polarity) == ("work_authorized", "US", "positive")


@pytest.mark.parametrize("label", [
    "Are you not legally work authorized to work in the US?",
    "Are you work authorized to work in the US without sponsorship?",
])
def test_work_authorized_wording_keeps_direction(label):
    assert read(label).meaning != "work_authorized"


def test_where_you_live_if_in_a_country_is_still_where_you_live():
    field = Field(key="k", label="If located in the US, in what city and state do you reside?", control="text")
    assert guard(field, Meaning("current_location")) != UNKNOWN
    for label in ("In what city in Canada do you reside?", "If you are not located in the US, where do you reside?"):
        assert guard(Field(key="k", label=label, control="text"), Meaning("current_location")) == UNKNOWN
