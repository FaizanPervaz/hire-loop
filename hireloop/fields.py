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


def _status(name, label, meanings, help):
    return Entry(f"work_status.{{country}}.{name}", "Right to work", label, "yes_no", group="legal",
                 meanings=meanings, help=help)


def _legal(name, label, control="yes_no", meanings=None, help=""):
    return _fact("Standing answers", name, label, control, meanings, group="legal", help=help)


def _agree(name, label, help):
    """A sentence about what the app does on application pages, and the line under it."""
    return Entry(f"consents.{name}", "Agreements", label, "yes_no", group="consent", meanings=(name,), help=help)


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
    _status("authorized", "I am allowed to work in {country} today.", ("work_authorized", "authorized_countries",
                                                                     "authorized_without_sponsorship"),
            "The app answers this about {country} as you say."),
    _status("needs_sponsorship_now", "I need an employer's help with a visa to work in {country} now.",
            ("needs_sponsorship",), "The app answers visa questions about {country} as you say."),
    _status("needs_sponsorship_future", "I will need that help later in {country}, even if not now.",
            ("needs_sponsorship",), "The app answers questions about later visas as you say."),
    _fact("Right to work", "citizenship", "Citizenship", "countries", group="legal"),
    # Each statement is a whole sentence with what the app does under it; the sentence belongs to the field.
    _legal("cv_is_complete", "My CV and my skills list show everything I can do and have done.", meanings=(),
           help="Yes: if a form asks for something that is not there, the app answers No."),
    _legal("sponsorship_elsewhere", "I need an employer's help to get a work visa in every country, except where I "
           "am a citizen and the countries I have answered one by one.", meanings=(),
           help="Yes: the app says you need sponsorship there."),
    _legal("at_least_18", "I am 18 or older.", help="The app answers age questions with this."),
    _legal("legal_name", "I have had a different legal name before.", help="The app answers this as you say."),
    _legal("noncompete", "I have signed an agreement that stops me from working for another company (a non-compete).",
           help="The app answers non-compete questions with this."),
    # Facts about one employer are lists, never one yes or no: "no" needs the person to say the list is complete.
    _cv("Work", "prior_employers", "Companies you have worked for", "list", ("prior_employment",)),
    _cv("Work", "employment_history", "Your jobs, with title and dates", "list", ()),
    _fact("Work", "prior_employers_complete", "These are all the companies I have ever worked for: {list}.", "yes_no",
          (), help="Yes: for any other company the app answers that you never worked there."),
    _fact("Work", "interviewed_companies", "Companies you have interviewed with", "list", ("prior_interview",)),
    _fact("Work", "interviewed_companies_complete",
          "These are all the companies I have had an interview with: {list}.", "yes_no", (),
          help="Yes: for any other company the app answers that you never interviewed there."),
    _legal("relative_companies", "Companies where a relative or close contact works", "list",
           ("conflict_of_interest",)),
    _legal("relative_companies_complete", "I have no relative or close friend at any company except: {list}.",
           meanings=(), help="Yes: for any other company the app answers that you know nobody there."),
    _legal("government_official", "I am a government official, or was one in the last five years.",
           help="The app answers this as you say."),
    _legal("government_official_relative", "A close relative of mine is a government official.",
           help="The app answers this as you say."),
    _legal("government_employment", "I work or have worked for a government body.", help="The app answers this as you say."),
    _legal("sanctioned_country", "I am a citizen or resident of Cuba, Iran, North Korea or Syria.",
           help="The app answers sanctions questions with this."),
    _legal("security_clearance", "I hold a security clearance that is valid today.",
           help="The app answers this as you say."),
    _legal("contact_current_employer", "A company may ask my current employer about me.", meanings=(),
           help="The app answers this as you say."),
    _legal("contact_preference", "How you prefer to be contacted", "text"),
    _agree("privacy_ack", "On application pages, I agree to privacy notices that only say my data is used for this "
           "application.", "The app ticks such a notice and no other."),
    _agree("role_terms_ack", "On application pages, I agree to the page's terms of use.",
           "Never contracts, arbitration, background checks or recordings: those stay open for you."),
    _agree("truth_certification", "On application pages, I confirm that my own details and my CV are true.",
           "The app ticks 'my answers are true' only on a form where it has written or worked out nothing. "
           "Otherwise that box is left for you."),
    _agree("marketing_opt_in", "On application pages, companies may send me advertising.",
           "The app ticks or leaves such a box as you say."),
    _agree("talent_pool_opt_in", "On application pages, companies may keep my data for other jobs.",
           "The app ticks or leaves such a box as you say."),
    _agree("message_opt_in", "On application pages, companies may send me text messages.",
           "The app ticks or leaves such a box as you say."),
    _fact("Voluntary questions", "decline_voluntary",
          "Do not answer voluntary questions (gender, origin, disability, military service).", "yes_no", (),
          group="voluntary", help="The app picks 'I do not wish to answer' where a form offers it."),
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
