"""The profile's fields: the only place that names them (systemdesign §14).

The app draws its profile screen from this list, the CV reading is limited by it, and the
meanings the agent knows are tied to it. A path that is missing from a profile is "not answered";
it is never sent as "no". Only `ordinary` fields may ever come from a CV.
"""

from dataclasses import dataclass

CONTROLS = ("text", "long_text", "number", "yes_no", "one_of", "many_of", "slider_range", "month_year",
            "countries", "list")
GROUPS = ("ordinary", "legal", "consent", "voluntary")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


@dataclass(frozen=True)
class Entry:
    path: str  # where the value stands in the profile; "{country}" is filled in per country
    section: str
    label: str
    control: str
    choices: tuple = ()
    from_cv: bool = False
    group: str = "ordinary"
    meanings: tuple = ()
    help: str = ""


def _fact(section, name, label, control="text", meanings=None, **rest):
    return Entry(f"facts.{name}", section, label, control, meanings=(name,) if meanings is None else meanings, **rest)


def _cv(section, name, label, control="text", meanings=None, **rest):
    return _fact(section, name, label, control, meanings, from_cv=True, **rest)


def _status(name, label, meanings):
    return Entry(f"work_status.{{country}}.{name}", "Right to work", label, "yes_no", group="legal",
                 meanings=meanings)


def _legal(name, label, control="yes_no", meanings=None, help=""):
    return _fact("Standing answers", name, label, control, meanings, group="legal", help=help)


def _agree(name, label):
    return Entry(f"consents.{name}", "Agreements", label, "yes_no", group="consent", meanings=(name,))


def _voluntary(name, label):
    return _fact("Voluntary questions", name, label, "one_of", choices=("decline",), group="voluntary")


ENTRIES = (
    _cv("You", "first_name", "First name"), _cv("You", "last_name", "Last name"),
    _cv("You", "full_name", "Full name"), _cv("You", "preferred_name", "Name you go by"),
    _fact("You", "pronouns", "Pronouns", "list"),
    _cv("You", "email", "E-mail"), _cv("You", "phone", "Phone"),
    _cv("You", "phone_country", "Country of your phone number"),
    _cv("You", "street", "Street", meanings=("address",)), _cv("You", "city", "City", meanings=("city", "current_location")),
    _cv("You", "state", "State or region"), _cv("You", "postal_code", "Postal code"),
    _cv("You", "current_location", "Where you live now, in a line"),
    _cv("You", "country_of_residence", "Country", help="The name or two letters, for example Pakistan or PK"),
    _cv("Links", "linkedin", "LinkedIn"), _cv("Links", "github", "GitHub"), _cv("Links", "website", "Website"),
    _cv("Links", "other_links", "Other links"),
    _cv("Work", "current_company", "Current or last employer"), _cv("Work", "current_title", "Current or last job title"),
    _cv("Work", "current_start_month", "Started there: month", "one_of", choices=MONTHS),
    _cv("Work", "current_start_year", "Started there: year", "number"),
    _cv("Work", "current_role", "You still work there", "yes_no"),
    _cv("Work", "current_end_month", "Left there: month", "one_of", (), choices=MONTHS),
    _cv("Work", "current_end_year", "Left there: year", "number", ()),
    _cv("Work", "years_experience", "Years of experience", "number"),
    Entry("skills", "Work", "Skills, with years for each", "list", from_cv=True,
          meanings=("skills", "skill_experience", "skill_years")),
    _cv("Work", "languages", "Languages you speak, with level", "list"),
    _cv("Education", "education", "Education, in a line"), _cv("Education", "school", "School or university"),
    _cv("Education", "degree", "Degree"), _cv("Education", "field_of_study", "Subject"),
    _cv("Education", "graduation_year", "Year you graduated", "number"),
    _cv("Education", "education_start_month", "Studies started: month", "one_of", choices=MONTHS),
    _cv("Education", "education_start_year", "Studies started: year", "number"),
    _cv("Education", "education_end_month", "Studies ended: month", "one_of", choices=MONTHS),
    _cv("Education", "education_end_year", "Studies ended: year", "number"),
    _fact("What you want", "job_kinds", "Kinds of jobs you want", "list", ()),
    _fact("What you want", "work_modes", "How you want to work", "many_of", (), choices=("Remote", "Hybrid", "On site")),
    _fact("What you want", "onsite_days_per_week_max", "Most days a week on site", "number", ()),
    _fact("What you want", "willing_onsite", "Willing to work on site", "yes_no"),
    _fact("What you want", "work_location", "Countries and cities you want to work in", "list"),
    _fact("What you want", "willing_to_relocate", "Willing to move", "yes_no"),
    _fact("What you want", "relocation_places", "Where you would move to", "list", ()),
    _fact("What you want", "salary_expectation", "Salary where you live", "slider_range",
          help="Before tax, with currency, and per year or month. Nothing is ever converted to another currency."),
    _fact("What you want", "salary_abroad", "Salary for jobs in other countries", "slider_range", (),
          help="Before tax. Choose its own currency: a form asking another one is left empty."),
    _fact("What you want", "salary_other", "Salary in one more currency", "slider_range", (),
          help="Only if some forms ask in a third currency."),
    _fact("What you want", "salary_single", "If a form wants one number, use", "one_of", (),
          choices=("lower", "middle", "upper")),
    _fact("What you want", "notice_period", "Notice period"), _fact("What you want", "start_date", "Earliest start"),
    _fact("What you want", "preferred_office", "Preferred office"),
    _fact("What you want", "coding_language", "Preferred coding language", "text", ()),
    _status("authorized", "Allowed to work there now", ("work_authorized", "authorized_countries",
                                                         "authorized_without_sponsorship")),
    _status("needs_sponsorship_now", "Need sponsorship now", ("needs_sponsorship",)),
    _status("needs_sponsorship_future", "Will need sponsorship later", ("needs_sponsorship",)),
    _fact("Right to work", "citizenship", "Citizenship", "countries", group="legal"),
    # Closing statements: said once by the person, never preset, and only then is a "no" theirs to give.
    _legal("cv_is_complete", "My CV and my skills are complete: what is not there, I do not have", meanings=()),
    _legal("sponsorship_elsewhere", "I need sponsorship in every country I have not listed as allowed", meanings=(),
           help="Countries you are a citizen of count as allowed."),
    _legal("at_least_18", "18 or older"),
    _legal("legal_name", "Used another legal name"),
    _legal("noncompete", "Bound by a non-compete or another agreement"),
    # Facts about one employer are lists, never one yes or no: "no" needs the person to say the list is complete.
    _cv("Work", "prior_employers", "Companies you have worked for", "list", ("prior_employment",)),
    _cv("Work", "employment_history", "Your jobs, with title and dates", "list", ()),
    _fact("Work", "prior_employers_complete", "That list is complete", "yes_no", ()),
    _fact("Work", "interviewed_companies", "Companies you have interviewed with", "list", ("prior_interview",)),
    _fact("Work", "interviewed_companies_complete", "That list is complete", "yes_no", ()),
    _legal("relative_companies", "Companies where a relative or close contact works", "list",
           ("conflict_of_interest",)),
    _legal("relative_companies_complete", "That list is complete", meanings=()),
    _legal("government_official", "Government official, now or in the last five years"),
    _legal("government_official_relative", "Related to a government official"),
    _legal("government_employment", "Worked for a government"),
    _legal("sanctioned_country", "Ties to a sanctioned country"),
    _legal("security_clearance", "Hold a security clearance"),
    _legal("contact_current_employer", "May your current employer be contacted", meanings=()),
    _legal("contact_preference", "How you prefer to be contacted", "text"),
    _agree("privacy_ack", "Tick plain privacy notices that only say my data is used for this application"),
    _agree("role_terms_ack", "Agree to the terms of an application page"),
    _agree("truth_certification", "Confirm that what you give is true"),
    _agree("marketing_opt_in", "Receive marketing messages"),
    _agree("talent_pool_opt_in", "Be kept in a talent pool"),
    _agree("message_opt_in", "Receive text messages"),
    _fact("Voluntary questions", "decline_voluntary", "Decline all voluntary questions", "yes_no", (),
          group="voluntary"),
    _voluntary("gender", "Gender"), _voluntary("race_ethnicity", "Race or ethnicity"),
    _voluntary("veteran_status", "Veteran status"), _voluntary("disability_status", "Disability"),
    _fact("Texts", "how_heard", "How you usually hear about jobs", "list"),
    _fact("Texts", "why_company", "A starting text for: why this company", "long_text"),
    _fact("Texts", "about_you", "About you", "long_text", ()),
    _fact("Texts", "how_i_use_ai", "How you use AI in your work", "long_text", ()),
    _fact("Texts", "proud_of", "Something you built or did that you are proud of", "long_text", ()),
    _fact("Texts", "looking_for", "What you look for in your next job", "long_text", ()),
    Entry("facts.resume", "You", "Your CV file", "text", meanings=("resume",), help="Set by uploading your CV"),
)

# Meanings no field answers, and why.
NO_FIELD = {
    "custom": "one company's own question",
    "has_skill": "proven from the CV and the skills list", "located_in": "proven from where the person lives",
    "cover_letter": "given per job", "why_role": "written per job", "experience_story": "written per job", "additional_info": "left empty",
    "referral": "depends on the job", "product_user": "depends on the company",
    "accommodation": "asked of the person each time", "visa_type": "not asked yet", "visa_expiry": "not asked yet",
    "sponsorship_type": "not asked yet", "permanent_residency": "not asked yet",
    "criminal_record": "asked each time", "export_control": "asked each time",
    "arbitration_agreement": "agreed to each time", "ai_policy_ack": "agreed to each time",
    "human_check": "a check for humans is the person's alone",
}


def by_path() -> dict:
    return {entry.path: entry for entry in ENTRIES}
