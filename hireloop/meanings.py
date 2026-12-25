"""What a question asks: the fixed meaning list, strict rules, do-not-reuse guard.

A rule must match the whole question, so an unexpected word gives `unknown`, never a guess.
"""

import hashlib
import re
from pathlib import Path

from hireloop import skills
from hireloop.text import NEVER_PROVEN, SENSITIVE, decode, normalise
from hireloop.text import is_question as text_is_question
from hireloop import countries
from hireloop.types import Answer, Field, Meaning, Option

_LIST = {
    "contact": "first_name last_name full_name preferred_name email phone phone_country address city state "
               "postal_code current_location country_of_residence linkedin github website other_links contact_preference",
    "document": "resume cover_letter",
    "work": "current_company current_title years_experience languages skills education school degree field_of_study "
            "graduation_year skill_experience skill_years has_skill current_start_month current_start_year current_role "
            "education_start_month education_start_year "
            "education_end_month education_end_year",
    "logistics": "start_date notice_period salary_expectation willing_to_relocate willing_onsite work_location located_in "
                 "preferred_office how_heard referral prior_employment prior_interview product_user additional_info",
    "legal": "work_authorized needs_sponsorship authorized_without_sponsorship authorized_countries visa_type "
             "visa_expiry sponsorship_type legal_name at_least_18 noncompete government_official "
             "government_official_relative government_employment security_clearance conflict_of_interest export_control "
             "sanctioned_country citizenship permanent_residency criminal_record",
    "consent": "privacy_ack truth_certification arbitration_agreement ai_policy_ack role_terms_ack marketing_opt_in "
               "talent_pool_opt_in message_opt_in",
    "demographic": "gender pronouns race_ethnicity veteran_status disability_status accommodation",
    "essay": "why_company why_role experience_story",
    "open": "custom",
    # A test that whoever fills the form is a human. Its answer is the person's alone: never filled, never kept.
    "check": "human_check",
}
KINDS = {name: kind for kind, names in _LIST.items() for name in names.split()}
UNKNOWN = Meaning("unknown")
# Changes when the list, rules or guard change; a saved `unknown` is then asked again.
VERSION = "sha256:" + hashlib.sha256(Path(__file__).read_text(encoding="utf-8").encode("utf-8")).hexdigest()

WORK_STATUS = frozenset({"work_authorized", "needs_sponsorship", "authorized_without_sponsorship"})
_COUNTRY_BOUND = WORK_STATUS | {"visa_type", "visa_expiry", "sponsorship_type"}

# Case-insensitive unless the pattern says otherwise: "US" must not match "tell us".
_COUNTRIES = {
    "US": (r"(?i:\bunited states(?: of america)?\b)|\bU\.S\.(?:A\.)?|\bUSA?\b"
           r"|(?i:(?<=\bin the )us\b|(?<=\bwithin the )us\b|(?<!north )(?<!south )(?<!latin )\bamerica\b)"),
    "GB": r"(?i:\bunited kingdom\b)|\bU\.K\.|\bUK\b",
    **{code: rf"(?i:\b{name}\b)" for code, name in {
        "CA": "canada", "IE": "ireland", "IN": "india", "DE": "germany", "FR": "france", "AU": "australia",
        "NZ": "new zealand", "SG": "singapore", "JP": "japan", "CN": "china", "NL": "netherlands", "ES": "spain",
        "PT": "portugal", "IT": "italy", "PL": "poland", "SE": "sweden", "CH": "switzerland", "IL": "israel",
        "BR": "brazil", "MX": "mexico", "AR": "argentina", "CO": "colombia", "KR": "south korea", "PK": "pakistan",
        "AE": "united arab emirates",
    }.items()},
}
# Regions, and countries with no code above: a country-bound question naming one is never `JOB`.
_ELSEWHERE = """afghanistan albania algeria armenia austria azerbaijan bahrain bangladesh belarus belgium
bolivia bosnia botswana brunei bulgaria cambodia cameroon chile costa_rica croatia
cuba cyprus czechia czech_republic denmark dominican_republic ecuador egypt el_salvador estonia
ethiopia finland georgia ghana greece guatemala honduras hong_kong hungary iceland
indonesia iran iraq jamaica jordan kazakhstan kenya kuwait latvia lebanon
libya lithuania luxembourg macedonia malaysia malta mauritius moldova mongolia montenegro
morocco myanmar nepal nicaragua nigeria north_korea norway oman panama paraguay
peru philippines puerto_rico qatar romania russia rwanda saudi_arabia senegal serbia
slovakia slovenia south_africa sri_lanka sudan syria taiwan tanzania thailand tunisia
turkey uganda ukraine uruguay uzbekistan venezuela vietnam yemen zambia zimbabwe
britain england scotland wales uae korea north_america south_america latin_america europe
european_union emea apac latam schengen türkiye turkiye""".split()
_REGION = re.compile(r"(?i:\b(?:" + "|".join(n.replace("_", " ") for n in _ELSEWHERE) + r")\b)|\bEU\b|\bEEA\b")
# One of these turns "yes" round: only a `negative` record may pass.
_NEGATION = re.compile(r"\b(?:not|no|non|never|unable|cannot|neither|nor|ineligible|incapable|unauthori[sz]ed|unwilling"
                       r"|lack(?:s|ed|ing)?)\b|n['’]t\b", re.I)
# One of these leaves the direction open: neither polarity passes.
_DOUBT = re.compile(r"\b(?:without|unless|except|denied|refused|rejected|revoked|barred|prohibited|prevent(?:s|ed)?)\b", re.I)
# "non-compete" names a thing, and "but not limited to" reverses nothing.
_NAMES = re.compile(r"\bnon[- ](?=compet|solicit|disclos)|\bbut (?:is |are )?not limited to\b", re.I)
# The usual end of a non-compete question; for any other meaning "prevent" leaves the direction open.
_OFFER_CLAUSE = re.compile(r"\bor prevent you from accepting a job offer\b", re.I)
_WITHOUT_SPONSOR = re.compile(r"\bwithout\b[^.?!]{0,60}?sponsor\w*", re.I)

# What a label must say before a legal meaning may be accepted: every pattern of the entry.
_ALLOWED = r"\b(?:authori[sz]ed|authori[sz]ation|eligible|entitled|permitted|right to|legally able)\b"
_WORK = r"\bwork"
_GOVERNMENT = r"\bgovernment"
# A second net under `consent_understood`: a box that speaks of any of these is never ticked.
_CONSENT_REFUSED = re.compile(
    r"arbitrat|\bwaiv|background|credit (?:check|report)|non[- ]?compet|non[- ]?disclos|\bnda\b|marketing|promotion"
    r"|\bmessag|\btexts?\b|\bsms\b|whatsapp|\bshar(?:e|ed|ing)\b|partners?\b|third[- ]part|talent (?:community|pool|network)"
    r"|future (?:job |career )?(?:opening|opportunit|role|position|job)|\bai\b|artificial intelligence|\brecord"
    r"|\bdrug|criminal|reference check|in touch|\bcontacted\b"
    # a special kind of data: the person's own decision, never a plain privacy notice
    r"|demographic|self.?identif|equal (?:employment )?opportunit|diversity|sensitive|special categor|health|medical"
    r"|disabilit|veteran|\bgender\b|\brace\b|racial|ethnic|sexual|biometric|religio", re.I)

REQUIRED = {
    "privacy_ack": (r"privacy|personal (?:data|information)|(?:collect|process)\w*\b.*\bdata",),
    "truth_certification": (r"\btrue\b|truthful|accurate|complete",
                            r"information|facts|statements|answers|application"),
    "work_authorized": (_ALLOWED, _WORK),
    "needs_sponsorship": (r"sponsor|\b(?:require|need)\w*\b.*\bvisas?\b|\bvisas?\b.*\b(?:require|need)",),
    "authorized_without_sponsorship": (_ALLOWED, _WORK, r"sponsor|\bany employer\b"),
    "authorized_countries": (r"\bcountr(?:y|ies)\b", _ALLOWED),
    "visa_type": (r"\bvisas?\b|right to work|work authori[sz]ation|immigration status",),
    "visa_expiry": (r"\bvisas?\b|permit|authori[sz]", r"expir|valid|until|end date"),
    "sponsorship_type": (r"sponsor|\bvisas?\b", r"\b(?:type|kind|what|which)\b"),
    "legal_name": (r"\blegal\b.*\bname\b|\bname\b.*\blegal", r"different|other|previous|former"),
    "at_least_18": (r"\b(?:18|eighteen)\b",),
    "noncompete": (r"non.?compet|non.?solicit|restrictive covenant|restrict|agreement",),
    "government_official": (_GOVERNMENT, r"\bofficial"),
    "government_official_relative": (_GOVERNMENT, r"\brelative|family|related to"),
    "government_employment": (_GOVERNMENT, r"\bwork|employ"),
    "conflict_of_interest": (r"conflict of interest|financial interest|relationship|\brelative",),
    "export_control": (r"export|sanction|\bitar\b",),
    "sanctioned_country": (r"citizen|resident|residency|located|national",
                           r"\b(?:cuba|iran|north korea|syria)\b|sanction|embargo"),
    "citizenship": (r"citizen|nationality",),
    "permanent_residency": (r"permanent residen|green card",),
    "criminal_record": (r"convict|felony|crim(?:e|inal)|misdemean",),
    # Whether one is held, never whether one could be got.
    "security_clearance": (r"^(?!.*\b(?:eligib\w*|obtain\w*|able to get)\b).*clearance",),
}


def named_countries(text: str) -> set[str]:
    """ISO codes of the countries named in the text."""
    return _named(text)


def _named(text: str) -> set[str]:
    return {code for code, pattern in _COUNTRIES.items() if re.search(pattern, text)}


# --- rules -----------------------------------------------------------------

_CO = r"\{company\}"
_JOB_REF = (r"(?:(?:country|location) (?:in which|where) (?:this|the) (?:job|role|position) is (?:located|based|listed)"
            r"|country (?:in which|for which) (?:you are applying(?: for a position)?|you applied)"
            r"|country in which the job you re applying for is located"
            r"|country in which this (?:job|role|position) is (?:located|based)"
            r"|country of employment|(?:country|location) of (?:this|the) (?:job|role|position)"
            r"|stated location of (?:this|the) role|this (?:country|location))")
_SELECTED_REF = (r"(?:location|country|countries) (?:that )?(?:you (?:have )?)?selected"
                 r"(?: above| (?:in )+(?:your |the )?(?:previous|prior|last) (?:response|question|answer))?")


def _place(n: int, words: str = "in|within") -> str:
    return (rf"(?: (?:{words}) (?:the )?(?:(?P<c{n}>xx[a-z][a-z])|(?P<job{n}>{_JOB_REF})"
            rf"|(?P<sel{n}>{_SELECTED_REF})))?")


_AUTH = (r"(?:(?:are you|will you be) (?:legally )?(?:work )?(?:authorized|authorised|eligible|entitled|permitted|legally able)"
         rf" to (?:legally |lawfully )?work(?: lawfully| full time)?(?: for {_CO})?"
         r"|(?:are you|will you be) (?:legally )?work (?:authori[sz]ed|eligible)"  # "work authorized in the US"
         r"|do you have (?:the |a )?(?:legal )?(?:right|authorization|authorisation) to work)")
_KIND_OF = r"(?:(?:visa|immigration|employment|employer|company|work) )*"
_ASK = r"(?:will|do|would) you (?:require|need)"
_KEEP = (r"(?: (?:or other employer assistance )?to (?:retain|obtain|continue|extend|maintain)"
         r"(?: (?:or )?(?:extend|maintain))* (?:your )?(?:work authorization(?: status)?|authorization to work))?")
_LEGAL = {
    "work_authorized": [_AUTH + _place(1) + rf"(?: for (?:our company|{_CO}))?"],
    "needs_sponsorship": [
        rf"{_ASK} (?:{_CO} s )?{_KIND_OF}sponsorship(?: from {_CO})?" + _KEEP +
        r"(?: for (?:a |an )?(?:work |employment )?(?:visa|permit|authorization|work authorization)(?: status)?)?"
        rf"(?: (?:in order )?to (?:legally )?work(?: (?:at|for) {_CO})?)?" + _place(1, "in|within|for"),
        rf"{_ASK} {_CO} to sponsor (?:you )?(?:for )?(?:a |an )?(?:work |employment )?(?:visa|permit)"
        + _place(1, "in|within|for"),
        rf"{_ASK} {_KIND_OF}sponsorship for a visa to remain in your current location",
        rf"{_ASK} {_CO} to (?:commence )?sponsor an immigration case(?: in order to employ you)?",
    ],
    "authorized_without_sponsorship": [
        _AUTH + _place(1) + r" without (?:the need for |needing |requiring )?" + _KIND_OF + "sponsorship"
        + _place(2),
        _AUTH + r" for any employer(?: in the country (?:outlined|listed) for this role)?" + _place(1),
    ],
}
_HEARD = rf"(?:us|{_CO}|this (?:job|role|position|opportunity))"
_WORKED = (rf"(?:been employed (?:by|at)|worked (?:for|at)|worked at or consulted for) {_CO}"
           rf"(?: or (?:a|an) {_CO} affiliate)?"
           r"(?: before| in the past| in any capacity| for any length of time)?"
           r"(?: as (?:a |an )?(?:employee|intern|contractor|consultant)(?: (?:or )?(?:a |an )?(?:intern|contractor|consultant))*)?"
           rf"(?: (?:this could include|note that (?:providing )?false)"
           rf"(?: (?!(?:competitor|client|also|select|yes|and are|agree|consent|authori\w*|sponsor\w*)\b)(?:{_CO}|\w+)){{1,30}})?")
_PLAIN = {
    "first_name": r"(?:what is your )?(?:legal )?(?:first|given) name",
    "last_name": r"(?:legal )?(?:last|family) name|(?:legal )?surname",
    "full_name": r"(?:full )?(?:legal )?name",
    "preferred_name": r"(?:what is your |optional )?preferred (?:first |last |full )?name(?: the name that you would like to be referred to as)?(?: please input your legal name in the first and last name fields above)?"
                      r"|what s the name you d prefer us to use(?: throughout the interview process)?",
    "email": r"email(?: address)?",
    "phone": r"phone(?: number)?",
    "postal_code": r"(?:zip|postal) code|what is the zip code of your primary residence",
    "current_location": r"(?:current )?location(?: city)?|where are you (?:currently )?(?:located|based)",
    "country_of_residence": r"(?:current )?country of residence|what is your current country of residence"
                            r"|(?:what|which) country (?:do you (?:currently )?(?:reside|live) in|are you based in)"
                            r"|(?:please )?select the country where you (?:currently )?(?:reside|live)"
                            r"|please choose the country in which you are located",
    "linkedin": r"linkedin(?: profile| url| profile url)?",
    "github": r"github(?: profile| url| profile url)?",
    "website": r"(?:personal )?website(?: url)?",
    "resume": r"resume(?: cv)?|cv",
    "cover_letter": r"cover letter",
    "current_company": r"(?:current|most recent) (?:company|employer)|who is your current or previous employer"
                       r"|please provide the name of your current (?:or most recent )?company",
    "current_title": r"current (?:job )?title|what is your current or previous job title",
    "pronouns": r"(?:optional )?(?:(?:what are|please share) your )?(?:personal |preferred |gender )*pronouns"
                r"(?: how should we refer to you in the third person)?",
    "how_heard": rf"(?:(?:how|where) did you (?:first |initially )?(?:hear|learn)|where have you learned) about "
                 rf"(?:{_HEARD}|the (?:job|role|company))(?: as an employer)?(?: (?:please )?select all that apply)?",
    "languages": r"please select all the languages you speak fluently",
    "state": r"which state or province do you currently live in",
    "address": r"what is the address from which you plan on working"
               r"(?: if you would need to relocate (?:please )?type relocating)?",
    "other_links": r"other links|twitter|portfolio(?: link)?|website or github"
                   r"|would you like to include your linkedin profile personal website or blog",
    "contact_preference": r"how should we communicate with you",
    "years_experience": r"how many years of (?:professional |work )?experience do you have",
    "start_date": r"when is the earliest you would (?:want to|like to|be able to) start(?: working with us)?"
                  r"|what is your earliest possible (?:start|starting) date|(?:earliest )?start date",
    "salary_expectation": r"what is your (?:desired|expected) (?:salary|compensation)(?: for this (?:role|position))?"
                          r"|(?:please mention your |what are your )?(?:salary|compensation) expectations?(?: gross year)?"
                          r"(?: private)?",
    "additional_info": r"additional information",
    "work_location": r"from where do you intend to work|in what cities are you available to work"
                     r"|please select the country or countries you anticipate working in"
                     r"(?: for the role in which you are applying)?"
                     r"|(?:we tend to open our vacancies across multiple locations )?"
                     r"please select the location you are open to working in",
    "authorized_countries": r"in what countries do you have the (?:unrestricted )?right to work",
    "gender": r"gender(?: identity)?",
    "race_ethnicity": r"race(?: ethnicity)?|ethnicity",
    "veteran_status": r"veteran status",
    "disability_status": r"disability status",
    "accommodation": r"please describe any need for (?:a )?reasonable accommodation(?: for this hiring process)?(?: no documentation required)?",
    "why_company": rf"why (?:{_CO}|do you want to (?:work (?:at|for)|join) {_CO})",
}
# Consents. A label that also speaks of another consent is bundled, and no single meaning.
_POLICY = rf"(?:{_CO}(?: s)? )?(?:(?:global )?(?:candidate|applicant) )?privacy (?:policy|notice|statement)"
# What a box may say and still be ticked without a person. Every word of the text must belong to one of these.
_POLICY = (rf"(?:(?:the|our|this|{_CO}(?: s)?) )*(?:(?:global|applicant and candidate|candidate and applicant|candidate|applicant|job|recruitment|recruiting) )*"
           r"(?:data )?(?:privacy|data protection) (?:policy|notice|statement)")
# A company the field does not know by name: at most two words, none that could ask for something else.
_NAME = (r"(?:(?!(?:and|or|to|i|you|my|the|a|an|terms|conditions|agreement|any|anyone|everyone|others|all|affiliates"
         r"|vendors|sell\w*|also|not|no|policy|notice|statement)\b)\w+(?: s)? )")
_NAMED_POLICY = (rf"(?:(?:the|our|this) )?{_NAME}{{0,2}}(?:(?:global|applicant and candidate|candidate|applicant|job"
                 r"|recruitment|recruiting) )*(?:data )?(?:privacy|data protection) (?:policy|notice|statement)")
_APPLICATION = r"(?:this|my|the) (?:job )?(?:application|candidacy)(?: for (?:this|the) (?:position|role|job))?"
_PURPOSE = (rf"(?: (?:for the purposes? of(?: assessing)?|for|in connection with|as part of|to process) {_APPLICATION})?")
_VERB = r"(?:read|reviewed|acknowledge|agree|consent|understand|understood|accept|confirm)"
_LEAD = (r"(?:by (?:checking this box|selecting i agree|submitting (?:this|my) application"
         r"|clicking (?:the )?(?:acknowledge )?button) )?(?:please )?(?:(?:i|you) )?(?:(?:have|hereby) )?")
_HOLD = r"(?:collecting|collection|storing|storage|processing|use|using)(?: of)?"
_PRIVACY_CLAUSES = [
    _POLICY,
    rf"{_LEAD}(?:review and )?{_VERB}(?: (?:and )?{_VERB})*(?: that i (?:have )?(?:read|reviewed)(?: and understood)?)?"
    rf"(?: (?:to|with))? (?:the specific )?{_POLICY}(?: applicable to the country where you are applying)?",
    rf"{_LEAD}(?:consent|agree) to (?:{_CO}(?: s)? )?(?:the )?{_HOLD}(?: (?:and )?{_HOLD})* (?:of )?(?:my )?"
    r"(?:responses to the demographic data surveys(?: above)?|responses as personal data"
    rf"|(?:personal )?(?:data|information)){_PURPOSE}(?: (?:in accordance with|as described in) {_POLICY})?",
    rf"{_LEAD}(?:review and )?(?:acknowledge|understand|agree) (?:that )?(?:my application|the information i (?:have )?"
    rf"provided as part of this job application) will be processed in accordance with {_POLICY}",
    rf"by clicking the acknowledge button you acknowledge that {_CO} processes data in accordance with {_POLICY}",
    rf"do you consent to {_CO} processing your personal information for the purpose of assessing your candidacy "
    rf"for this position in accordance with {_POLICY}",
    rf"please review the linked document(?: {_POLICY})? and acknowledge that you have read it",
    r"processing of personal data",
    # General forms of an ordinary notice.
    rf"{_LEAD}(?:read|reviewed) (?:and understood )?{_NAMED_POLICY}",
    rf"{_LEAD}(?:acknowledge|understand|agree) that my (?:personal )?(?:data|information) (?:will|may) be processed "
    rf"(?:for the purposes? of|for|in connection with) {_APPLICATION}(?: (?:in accordance with|as described in) "
    rf"{_NAMED_POLICY})?",
    rf"{_LEAD}(?:consent|agree) to (?:{_CO}(?: s)? |{_NAME}{{1,2}})processing (?:of )?my (?:personal )?"
    rf"(?:data|information) (?:for the purposes? of|for|in connection with) {_APPLICATION}"
    rf"(?: (?:in accordance with|as described in) {_NAMED_POLICY})?",
]
_TRUE = r"(?:true|accurate|complete|correct)"
_TRUTH_CLAUSES = [
    r"(?:by (?:checking this box|submitting (?:this|my) application) )?i (?:hereby )?(?:certify|confirm|declare|attest)"
    r" that (?:the |all (?:the )?)?(?:facts set forth|(?:information|answers|statements)"
    r"(?: (?:i )?(?:have )?(?:given|provided|contained|submitted))?)"
    r"(?: in (?:this|my) (?:job )?application(?: for employment)?)? (?:is|are) "
    rf"{_TRUE}(?: (?:and )?{_TRUE})*(?: to the best of my knowledge)?"
    r"(?: i understand that (?:any )?(?:false|misleading) (?:statements?|information)(?: or omissions)?"
    r" (?:may|will|can) (?:result in|lead to) (?:disqualification(?: from employment consideration)?"
    r"|rejection|dismissal|termination)(?: or if employed in termination| or termination| or dismissal)?)?",
]
# Options that add nothing to what the question says.
_PLAIN_OPTIONS = {"yes", "no", "i agree", "agree", "i acknowledge", "acknowledge", "i accept", "accept", "confirm",
                  "i confirm", "i consent", "acknowledge confirm", "select", ""}
# The terms of the application page or its site, and nothing else: a job's or an offer's terms are not these.
_SITE = r"(?:application|application page|job board|careers? (?:page|site)|website|site)"
_TERMS = (rf"(?:(?:the|our|this|{_CO}(?: s)?) )*(?:{_SITE} )?"
          rf"(?:terms (?:of (?:use|service)|and conditions)(?: (?:of|for) (?:this|the) {_SITE})?"
          rf"|terms (?:of|for) (?:this|the) {_SITE})")
_TERMS_CLAUSES = [rf"{_LEAD}(?:read and )?{_VERB}(?: (?:and )?{_VERB})*(?: (?:to|with))? {_TERMS}"]
_CONSENT_CLAUSES = {"privacy_ack": _PRIVACY_CLAUSES, "truth_certification": _TRUTH_CLAUSES,
                    "role_terms_ack": _TERMS_CLAUSES}


def _company_in(field: Field) -> str:
    """The company name the field's key left out of the label, or "". The guard is not told it."""
    if "{company}" not in field.key:
        return ""
    pattern = re.escape(field.key).replace(re.escape("{company}"), "(?P<name>.+?)", 1)
    found = re.fullmatch(pattern.replace(re.escape("{company}"), "(?P=name)"), normalise(field.label, ""))
    return found["name"] if found else ""


def consent_understood(field: Field, name: str) -> bool:
    """Whether the whole text of the box is one or more plain clauses, at least one of them of this kind.

    The one check for rules, AI readings and saved meanings. Label, help and every option that says
    more than yes or no are read; anything left over, or no text at all, is False.
    """
    wanted = _CONSENT_CLAUSES.get(name)
    if wanted is None or _CONSENT_REFUSED.search(
            decode("\n".join([field.label, field.help, *(o.label for o in field.options)]))):
        return False
    # A box about the terms says nothing else, and no other yes reaches a box that speaks of terms.
    kinds = ("role_terms_ack",) if name == "role_terms_ack" else ("privacy_ack", "truth_certification")
    every = "|".join(f"(?:{clause})" for kind in kinds for clause in _CONSENT_CLAUSES[kind])
    company = _company_in(field)
    options = [o.label for o in field.options if normalise(o.label, "") not in _PLAIN_OPTIONS]
    texts = [_rule_text(text, company) for text in (field.label, field.help, *options) if text.strip()]
    if not texts or not all(re.fullmatch(rf"(?:{every})(?: (?:and )?(?:{every}))*", text) for text in texts):
        return False
    return any(re.search(rf"(?:\A| )(?:{clause})(?= |\Z)", text) for clause in wanted for text in texts)


# The place in a relocation question: words that do not add a second question or a condition.
_PLACE_WORD = r"(?!(?:and|you|if|within|when|authori[sz]\w*|sponsor\w*|visa|expense|cost|without|unpaid)\b)\w+"
_WHERE = rf"{_PLACE_WORD}(?: {_PLACE_WORD}){{0,11}}"
# A non-compete question asks about an agreement with another employer.
_NONCOMPETE = [
    rf"are you (?:currently )?subject to any non compete or non solicitation agreements?"
    rf"(?: that would impact your ability to work at {_CO} or prevent you from accepting a job offer from {_CO})?",
    r"are you subject to any employment agreements and or post employment restrictions with your current employer "
    r"or a past employer",
]
# Other ways of asking about earlier work here; contractors count.
_ENGAGED = [
    rf"have you been employed (?:or otherwise engaged )?by (?:an |a )?{_CO}(?: entity)?"
    rf"(?: or any subsidiary affiliate or business unit of {_CO})? in the past"
    r"(?: previous independent contractors select yes| whether on a full time or part time basis)?",
    rf"do you currently or have you previously worked at {_CO}(?: or a company acquired by {_CO})?"
    r"(?: as an employee contractor consultant or temp)?",
]
# Yes-or-no questions: a match carries positive polarity.
_YES_NO = {
    "willing_to_relocate": [
        r"are you (?:open to relocation|planning to relocate|willing to relocate)(?: for this (?:role|position))?",
        rf"are you (?:currently )?(?:based|located|living) in or (?:willing|able|open) to relocat(?:e|ing) to {_WHERE}",
        rf"do you currently live in or plan to relocate to {_WHERE}",
        r"(?:the person in this role is required to live within \d+ miles commuting distance of the office where "
        r"the role is listed )?are you currently based within \d+ miles of the job location or able to relocate "
        r"there before your start date"],
    "willing_onsite": [
        r"are you (?:open|willing) to (?:working|work) (?:in person|on ?site|from) (?:in )?"
        r"(?:one of our offices|the office|our office)(?: \d+ (?:of the time|days (?:a|per) week))?",
        r"i acknowledge that this is a hybrid role and agree to work (?:\w+ )days (?:a|per) week in the office"],
    "at_least_18": [r"are you (?:at least 18(?: years (?:of age|old))?|18 (?:years (?:of age|old) )?or older)"],
    "product_user": [rf"have you (?:ever )?used {_CO}(?: before)?"],
}
_PRIOR_MEANINGS = {
    "prior_interview": rf"have you (?:ever |previously )?interviewed (?:at|with|for) {_CO}(?: before)?",
}
_PRIOR = (rf"have you (?:ever |previously )?{_WORKED}"
          rf"|(?:do you|are you) currently (?:or )?have you (?:ever |previously )?{_WORKED}")
_RESIDES = re.compile(r"(?:are you currently (?:located|based) in|do you (?:currently )?(?:live|reside) in)"
                      r" (?:the )?xx([a-z][a-z])")


# A bracket that only names the unit of the answer. It is put aside for matching; the label keeps it.
_UNIT = (r"(?:usd|eur|gbp|inr|pkr|cad|aud|chf|sgd|[$€£₹]|gross|net|annual(?:ly)?|yearly|monthly|hourly|per|a|in|/"
         r"|year|annum|month|hour)")
# Only a currency, "gross", "net" or "per" makes it a unit: "(in a year)" says when, and changes the answer.
_UNIT_MARK = r"(?=[^)]*(?:\b(?:usd|eur|gbp|inr|pkr|cad|aud|chf|sgd|gross|net|per)\b|[$€£₹]))"
_UNIT_BRACKET = re.compile(rf"\({_UNIT_MARK}\s*{_UNIT}(?:[\s,/]*{_UNIT})*\s*\)", re.I)
# In a sentence about the right to work nothing is put aside at all.
_STATUS_SENTENCE = re.compile(r"authori[sz]|sponsor|\bvisas?\b|immigration|right to work|work permit|citizen|eligib", re.I)


def _rule_text(label: str, company: str) -> str:
    text = decode(label).replace("’", "'")
    text = re.sub(r"\((?:hyper)?link\)|\(opens in (?:a )?new (?:tab|window)\)", " ", text, flags=re.I)
    text = re.sub(r"\((?:e\.?g\.?|i\.e\.|for example|such as)[^)]*\)", " ", text, flags=re.I)
    text = re.sub(r"\((?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|io|org|net|ai)(?:/[\w./-]*)?\)", " ", text)  # a bare link
    text = re.sub(r"\((?:(?:she|he|they)/[\w/]+[;,]? ?)+(?:etc\.?)?\)", " ", text, flags=re.I)
    if not _STATUS_SENTENCE.search(text):
        text = _UNIT_BRACKET.sub(" ", text)
    text = text.replace("(s)", "").replace("n't", " not")
    for code, pattern in _COUNTRIES.items():
        text = re.sub(pattern, f" xx{code.lower()} ", text)
    return normalise(text, company)


# Time phrases the rules take out of a sentence before matching it.
_TIME_WORDS = (r"\b(?:now|currently) or (?:will you )?(?:at any time )?in the future\b"
               r"|\bin the future\b|\b(?:now|currently)\b")


def _when(name: str, text: str) -> str:
    """The time a work-status question asks about. Rules and guard both use this."""
    now = re.search(r"\b(?:now|currently|today|presently|at present)\b", text)
    future = re.search(r"\bfuture\b", text)
    if now and future:
        return "now_or_future"
    if now or future:
        return "now" if now else "future"
    return "now_or_future" if name == "needs_sponsorship" else "now"


def _legal_candidates(text: str) -> list[Meaning]:
    bare = " ".join(re.sub(_TIME_WORDS, " ", text).split())
    found = []
    for name, patterns in _LEGAL.items():
        for pattern in patterns:
            match = re.fullmatch(pattern, bare)
            if not match:
                continue
            groups = {k: v for k, v in match.groupdict().items() if v}
            countries = {v[2:].upper() for k, v in groups.items() if k.startswith("c")}
            if len(countries) > 1:
                continue
            selected = any(k.startswith("sel") for k in groups)
            country = countries.pop() if countries else ("SELECTED" if selected else "JOB")
            sponsor = name != "work_authorized"
            found.append(Meaning(name, country, _when(name, text), "positive", "this" if sponsor else None))
            break
    return found


# Exact labels of an education entry's fields.
_SCHOOL_LABELS = {"school": "school", "degree": "degree", "discipline": "field_of_study",
                  "field of study": "field_of_study", "major": "field_of_study",
                  "graduation year": "graduation_year", "year of graduation": "graduation_year"}
_EDUCATION_DATE = re.compile(r"(start|end) date (month|year)")
# Greenhouse ids of the education section; a job entry's dates are named differently.
_EDUCATION_ID = re.compile(r"(?:start|end)-(?:month|year)--\d+")
_LIVE_OR_MOVE = re.compile(
    r"(?:are you|do you) (?:currently )?(?:live|living|reside|residing|based|located) (?:in )?"
    r"(?:(?!not\b)\w+ ){1,8}?or (?:are you |would you be |do you plan to be )?(?:willing|open|able) (?:and able )?"
    r"to relocat\w+(?: (?:to |for )?(?:(?!expense|assistance|cost|without|not\b)\w+ ){0,6}(?!expense|assistance|cost)\w+)?")


# Greenhouse ids of the first job-history entry, which is the current job. Labels like "Title" say too little.
_CURRENT_JOB_IDS = {"company-name-0": "current_company", "title-0": "current_title",
                    "start-date-month-0": "current_start_month", "start-date-year-0": "current_start_year",
                    "current-role-0_1": "current_role"}


def _current_job(field: Field) -> list[Meaning]:
    name = next((_CURRENT_JOB_IDS[at.value] for at in field.locators
                 if at.by == "id" and at.value in _CURRENT_JOB_IDS), None)
    return [Meaning(name, polarity="positive" if name == "current_role" else None)] if name else []


def _education(field: Field, text: str) -> list[Meaning]:
    """School fields by exact label; dates only inside an education entry."""
    if name := _SCHOOL_LABELS.get(text):
        return [Meaning(name)]
    dated = _EDUCATION_DATE.fullmatch(text)
    in_education = "education" in field.section.lower() or any(
        _EDUCATION_ID.fullmatch(at.value) for at in field.locators)
    return [Meaning(f"education_{dated[1]}_{dated[2]}")] if dated and in_education else []


def propose(field: Field, company: str) -> list[Meaning]:
    """Every meaning a rule reads in the label. Unchecked: see `guard`."""
    text = _rule_text(field.label, company)
    found = [Meaning(name) for name, pattern in _PLAIN.items() if re.fullmatch(pattern, text)]
    if re.fullmatch(_PRIOR, text):
        found.append(Meaning("prior_employment", None, "past", "positive", "this"))
    if any(re.fullmatch(p, text) for p in _NONCOMPETE):
        found.append(Meaning("noncompete", None, None, "positive", "other"))
    if any(re.fullmatch(p, text) for p in _ENGAGED):
        found.append(Meaning("prior_employment", None, "past", "positive", "this"))
    found += [Meaning(name, None, "past", "positive", "this")
              for name, pattern in _PRIOR_MEANINGS.items() if re.fullmatch(pattern, text)]
    found += [Meaning(name, None, None, "positive", "this" if name == "product_user" else None)
              for name, patterns in _YES_NO.items() if any(re.fullmatch(p, text) for p in patterns)]
    found += [Meaning(name, polarity="positive") for name in _CONSENT_CLAUSES if consent_understood(field, name)]
    if resides := _RESIDES.fullmatch(text):
        found.append(Meaning("country_of_residence", resides[1].upper(), None, "positive", None))
    found += _education(field, text)
    found += [m for m in _current_job(field) if m.meaning not in {f.meaning for f in found}]
    if _LIVE_OR_MOVE.fullmatch(text):
        places = {code[2:].upper() for code in re.findall(r"\bxx[a-z]{2}\b", text)}
        if len(places) <= 1:
            found.append(Meaning("willing_to_relocate", places.pop() if places else None, None, "positive", None))
    if asked := skills.question(field.label):
        found.append(Meaning(asked[0], polarity="positive" if asked[0] == "skill_experience" else None))
    return found + _legal_candidates(text)


# --- guard -----------------------------------------------------------------

# The words that say a label asks for a different name from the one proposed. A preferred name may be
# asked for in parts ("Preferred Last Name"); the profile answers the part the label names.
_NOT_THIS_NAME = r"middle|maiden|former|previous|birth"
_OTHER_PARTS = {
    "first_name": re.compile(rf"\b(?:{_NOT_THIS_NAME}|last|family|surname|full)\b"),
    "preferred_name": re.compile(rf"\b(?:{_NOT_THIS_NAME})\b"),
    "last_name": re.compile(rf"\b(?:{_NOT_THIS_NAME}|first|given|full)\b"),
    # A label naming both first and last asks for the full name.
    "full_name": re.compile(rf"\b(?:{_NOT_THIS_NAME})\b|\A(?!.*\b(?:last|family|surname)\b).*\b(?:first|given)\b"),
}


_RELOCATE_AND_MORE = re.compile(
    r"\bwithin (?:\w+ )?(?:days?|weeks?|months?)\b|(?<!willing )(?<!able )\band\b(?! (?:able|willing)\b)", re.I)


def _direction_holds(proposed: Meaning, text: str) -> bool:
    """Whether the text's negations agree with the proposed polarity."""
    text = _NAMES.sub("", text)
    if proposed.meaning == "noncompete":
        text = _OFFER_CLAUSE.sub("", text)
    negations = 0
    if proposed.meaning == "authorized_without_sponsorship":
        text = _WITHOUT_SPONSOR.sub(" ", text)  # part of the meaning, not a reversal
    elif proposed.meaning == "needs_sponsorship":
        text, negations = _WITHOUT_SPONSOR.subn(" sponsorship ", text)
    negations += len(_NEGATION.findall(text))
    if _DOUBT.search(text) or negations > 1:
        return False
    return proposed.polarity == ("negative" if negations else "positive")


def is_question(field: Field) -> bool:
    """Whether the field's label asks something (see `text.is_question`)."""
    return text_is_question(field.label, [o.label for o in field.options])


_WHETHER_THERE = re.compile(r"(?i)^\s*(?:are|do|is|will) (?:you )?.{0,30}?\b(?:located|based|live|living|reside|"
                            r"residing)\b.{0,10}?\b(?:in|near|within)\b")


def not_where_they_live(field: Field) -> bool:
    """A question of yes or no about a place asks whether they are there, not where they live."""
    offered = {normalise(o.label, "") for o in field.options}
    return bool(offered) and offered <= {"yes", "no"} or bool(_WHETHER_THERE.search(decode(field.label)))


def guard(field: Field, proposed: Meaning) -> Meaning:
    """The proposal if it is safe to use for this field, else `UNKNOWN`. For cache, rule and AI alike."""
    if proposed.meaning == "human_check":  # it only ever stops a fill, so nothing can make it unsafe
        return proposed
    if not is_question(field):
        return UNKNOWN
    kind = KINDS.get(proposed.meaning)
    if kind is None or not field.label.strip():
        return UNKNOWN
    if proposed.meaning == "current_location" and not_where_they_live(field):
        return UNKNOWN
    text = decode(f"{field.label}\n{field.help}" if kind == "legal" else field.label)
    # A skill or a place is proven from the CV and the details: never an answer about law, consent or the person.
    # A place question is made of words about the job ("office", "role"); a skill question stays barred by them.
    bar = {"has_skill": SENSITIVE, "located_in": NEVER_PROVEN}.get(proposed.meaning)
    if bar and bar.search(decode("\n".join([field.label, field.help, *(o.label for o in field.options)]))):
        return UNKNOWN

    if proposed.meaning in _CONSENT_CLAUSES and not consent_understood(field, proposed.meaning):
        return UNKNOWN
    # A single box is a tick: only consent readings may reach it.
    if field.control == "checkbox" and kind != "consent" and proposed.meaning != "unknown":
        return UNKNOWN

    if proposed.meaning in _OTHER_PARTS and _OTHER_PARTS[proposed.meaning].search(normalise(field.label, "")):
        return UNKNOWN
    # Moving by a deadline, or moving and something else, is more than being willing to move.
    if proposed.meaning == "willing_to_relocate" and _RELOCATE_AND_MORE.search(decode(field.label)):
        return UNKNOWN

    # The label alone must support a legal meaning: help text cannot lend it the words.
    label = decode(field.label)
    if not all(re.search(pattern, label, re.I | re.S) for pattern in REQUIRED.get(proposed.meaning, ())):
        return UNKNOWN
    sponsorship = re.search(r"sponsor|\bvisas?\b", text, re.I)
    any_employer = re.search(r"\bany employer\b", text, re.I)
    if proposed.meaning == "work_authorized" and (sponsorship or any_employer):
        return UNKNOWN
    if proposed.meaning == "needs_sponsorship" and re.search(
            r"(?:authori[sz]ed|eligible|entitled|permitted) to (?:\w+ )?work", text, re.I):
        return UNKNOWN

    # "Are you under 18?" is not the question "are you at least 18?" asked positively.
    if proposed.meaning == "at_least_18" and proposed.polarity != "negative" \
            and re.search(r"\bunder\b|\byounger\b|\bbelow\b|\bminor\b", text, re.I):
        return UNKNOWN

    countries = _named(text)
    # "If located in the US, where do you live?" asks for where the applicant lives, whichever country that is.
    if proposed.meaning == "current_location" and proposed.country is None \
            and re.match(r"\s*if (?:you are )?(?:currently )?(?:located|based|residing) in\b", text, re.I):
        countries = set()
    # "Which U.S. state or Canadian province do you reside in?": the countries say what the list holds.
    # The profile answers only when the person lives in one of them.
    if proposed.meaning == "state" and proposed.country is None \
            and re.search(r"\byou(?:r)?\b", text, re.I) \
            and re.search(r"\b(?:reside|residing|live|living|located|based)\b", text, re.I):
        countries = set()
    if len(countries) > 1 or (countries and proposed.country not in countries):
        return UNKNOWN
    if proposed.meaning in _COUNTRY_BOUND:
        if proposed.country is None or _REGION.search(text):
            return UNKNOWN
        selects = re.search(r"\b(?:selected|chosen|chose|previous (?:response|question|answer))\b", text, re.I)
        if bool(selects) != (proposed.country == "SELECTED"):
            return UNKNOWN
    if proposed.country not in (None, "JOB", "SELECTED") and proposed.country not in countries:
        return UNKNOWN
    if proposed.meaning in WORK_STATUS and proposed.when != _when(proposed.meaning, normalise(field.label, "")):
        return UNKNOWN
    if proposed.country == "SELECTED" and not field.context:
        return UNKNOWN

    if proposed.polarity is not None and not _direction_holds(proposed, text):
        return UNKNOWN
    if proposed.meaning in WORK_STATUS and proposed.polarity is None:
        return UNKNOWN
    yes_no = {o.label.strip().lower() for o in field.options} >= {"yes", "no"}
    if kind == "legal" and yes_no and proposed.polarity is None:
        return UNKNOWN
    return proposed


def ai_may_agree(field: Field, meaning: Meaning) -> bool:
    """Whether a reading that came from the AI may tick a box or agree to something."""
    return consent_understood(field, meaning.meaning)


def understand(field: Field, company: str, *, guarded: bool = True) -> Meaning:
    """The one meaning the rules give this field, or `UNKNOWN`. `guarded=False` is for measuring."""
    candidates = list(dict.fromkeys(propose(field, company)))
    # A rule for the whole label wins over reading part of it as the name of a skill.
    plain = [c for c in candidates if not c.meaning.startswith("skill_")]
    candidates = plain or candidates
    if len(candidates) != 1:
        return UNKNOWN
    return guard(field, candidates[0]) if guarded else candidates[0]


def pick(field: Field, answer: Answer, saved_options: dict | None = None) -> Option | None:
    """The one offered option that is this answer. None or several is no match, never the nearest."""
    saved = saved_options or {}
    wanted = {normalise(answer.canonical, ""), normalise(answer.text, "")} - {""}
    found = [o for o in field.options
             if saved.get(normalise(o.label, "")) == answer.canonical or normalise(o.label, "") in wanted]
    return found[0] if len(found) == 1 else None


# What the words after "yes" or "no" may claim, and the status facts that make each claim true.
_NEED = r"(?:need|require)"
_SPONSORSHIP = r"(?:(?:visa|immigration) )?sponsorship"
# Only the job's country: the status passed in is the status for that country.
_AT_JOB = (r"(?: to (?:legally )?work)?"
           r"(?: in the country (?:where|in which) (?:the|this) (?:job|role|position) is (?:located|based))?")
_CLAIMS = [
    (r"no restrictions?", lambda ok, now, later: ok and not now and not later),
    (rf"(?:and )?(?:i )?(?:do not and will not|do not|will not) {_NEED} {_SPONSORSHIP}(?: now or in the future)?"
     rf"{_AT_JOB}", lambda ok, now, later: not now and not later),
    (rf"without {_SPONSORSHIP}", lambda ok, now, later: ok and not now and not later),  # says they may work
    # The present tense means now; only "will" speaks of later.
    (rf"(?:but |and )?(?:i (?:will )?{_NEED} (?:visa )?sponsorship now|i {_NEED} (?:visa )?sponsorship"
     r"|with (?:visa )?sponsorship)", lambda ok, now, later: now),
    (rf"(?:but |and )?i will {_NEED} (?:visa )?sponsorship(?: in the future)?", lambda ok, now, later: later),
    (rf"i am (?:currently )?(?:legally )?authori[sz]ed to work{_AT_JOB}", lambda ok, now, later: ok),
]


# "British Citizen / Visa Required / Visa Holder": choices that name what a person is, not yes or no.
_CITIZEN = re.compile(r"(.+?) (?:citizen|national)(?:ship)?")
_VISA_NEEDED = re.compile(r"(?:i )?(?:will )?(?:require|need)s? (?:a )?(?:work )?visa(?: sponsorship)?"
                          r"|(?:work )?visa (?:sponsorship )?(?:is )?(?:required|needed)")


def standing_option(field: Field, country: str | None, status: dict | None, citizenship) -> Option | None:
    """Of such choices, the one the person's own facts make true for this country, else None.

    Only where the list offers both a citizen of the country and needing a visa. A citizen of it is the first;
    who said they need sponsorship there, and not that they may work, is the second. A visa already held is
    never claimed.
    """
    citizen, needed = [], []
    for option in field.options:
        words = normalise(option.label, "")
        named = _CITIZEN.fullmatch(words)
        if named and country in countries.of_nationality(named[1]):
            citizen.append(option)
        elif _VISA_NEEDED.fullmatch(words):
            needed.append(option)
    if len(citizen) != 1 or len(needed) != 1:
        return None
    if country in (citizenship or ()):
        return citizen[0]
    if status and status.get("needs_sponsorship_now") is True and status.get("authorized") is not True:
        return needed[0]
    return None


def work_status_option(field: Field, answer: Answer, status: dict) -> Option | None:
    """The one yes-or-no option of a work-status question that is wholly true, else None.

    `status` is the profile's work status for the job's country. Words after a matching "yes"
    or "no" that are not understood, or a status fact that is missing, give None.
    """
    facts = [status.get(name) for name in ("authorized", "needs_sponsorship_now", "needs_sponsorship_future")]
    true = []
    for option in field.options:
        head = re.match(r"\s*(yes|no)\b[\s,.:;!\-–—]*(.*)", option.label, re.I | re.S)
        if not head or head[1].lower() != answer.canonical:
            continue
        words = normalise(decode(head[2]).replace("’", "'").replace("n't", " not"), "")
        if not words:
            true.append(option)
            continue
        claim = next((holds for pattern, holds in _CLAIMS if re.fullmatch(pattern, words)), None)
        if claim is None or None in facts:
            return None
        if claim(*facts):
            true.append(option)
    return true[0] if len(true) == 1 else None
