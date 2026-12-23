"""What a question asks: the fixed meaning list, strict rules, do-not-reuse guard.

A rule must match the whole question, so an unexpected word gives `unknown`, never a guess.
"""

import hashlib
import re
from pathlib import Path

from hireloop import skills
from hireloop.text import decode, normalise
from hireloop.types import Answer, Field, Meaning, Option

_LIST = {
    "contact": "first_name last_name full_name preferred_name email phone phone_country address city state "
               "postal_code current_location country_of_residence linkedin github website other_links contact_preference",
    "document": "resume cover_letter",
    "work": "current_company current_title years_experience languages skills education school degree field_of_study "
            "graduation_year skill_experience skill_years current_start_month current_start_year current_role "
            "education_start_month education_start_year "
            "education_end_month education_end_year",
    "logistics": "start_date notice_period salary_expectation willing_to_relocate willing_onsite work_location "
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
_NAMES = re.compile(r"\bnon[- ](?=compet|solicit|disclos)", re.I)
_WITHOUT_SPONSOR = re.compile(r"\bwithout\b[^.?!]{0,60}?sponsor\w*", re.I)

# What a label must say before a legal meaning may be accepted: every pattern of the entry.
_ALLOWED = r"\b(?:authori[sz]ed|authori[sz]ation|eligible|entitled|permitted|right to|legally able)\b"
_WORK = r"\bwork"
_GOVERNMENT = r"\bgovernment"
REQUIRED = {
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
    return {code for code, pattern in _COUNTRIES.items() if re.search(pattern, text)}


# --- rules -----------------------------------------------------------------

_CO = r"\{company\}"
_JOB_REF = (r"(?:(?:country|location) (?:in which|where) (?:this|the) (?:job|role|position) is (?:located|based|listed)"
            r"|country (?:in which|for which) (?:you are applying(?: for a position)?|you applied)"
            r"|country in which the job you re applying for is located"
            r"|country of employment|(?:country|location) of (?:this|the) (?:job|role|position)"
            r"|stated location of (?:this|the) role|this (?:country|location))")
_SELECTED_REF = (r"(?:location|country|countries) (?:that )?(?:you (?:have )?)?selected"
                 r"(?: above| (?:in )+(?:your |the )?(?:previous|prior|last) (?:response|question|answer))?")


def _place(n: int, words: str = "in|within") -> str:
    return (rf"(?: (?:{words}) (?:the )?(?:(?P<c{n}>xx[a-z][a-z])|(?P<job{n}>{_JOB_REF})"
            rf"|(?P<sel{n}>{_SELECTED_REF})))?")


_AUTH = (r"(?:(?:are you|will you be) (?:legally )?(?:authorized|authorised|eligible|entitled|permitted|legally able)"
         rf" to (?:legally |lawfully )?work(?: lawfully| full time)?(?: for {_CO})?"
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
        rf"(?: to (?:legally )?work(?: (?:at|for) {_CO})?)?" + _place(1, "in|within|for"),
        rf"{_ASK} {_CO} to sponsor (?:you )?(?:for )?(?:a |an )?(?:work |employment )?(?:visa|permit)"
        + _place(1, "in|within|for"),
    ],
    "authorized_without_sponsorship": [
        _AUTH + _place(1) + r" without (?:the need for |needing |requiring )?" + _KIND_OF + "sponsorship"
        + _place(2),
    ],
}
_HEARD = rf"(?:us|{_CO}|this (?:job|role|position|opportunity))"
_WORKED = (rf"(?:been employed (?:by|at)|worked (?:for|at)) {_CO}"
           r"(?: before| in the past| in any capacity| for any length of time)?")
_PLAIN = {
    "first_name": r"(?:what is your )?(?:legal )?(?:first|given) name",
    "last_name": r"(?:legal )?(?:last|family) name|(?:legal )?surname",
    "full_name": r"(?:full )?(?:legal )?name",
    "preferred_name": r"(?:what is your )?preferred (?:first |last |full )?name",
    "email": r"email(?: address)?",
    "phone": r"phone(?: number)?",
    "postal_code": r"(?:zip|postal) code|what is the zip code of your primary residence",
    "current_location": r"(?:current )?location(?: city)?|where are you (?:currently )?(?:located|based)",
    "country_of_residence": r"(?:current )?country of residence|what is your current country of residence"
                            r"|(?:what|which) country (?:do you (?:currently )?(?:reside|live) in|are you based in)"
                            r"|(?:please )?select the country where you (?:currently )?(?:reside|live)",
    "linkedin": r"linkedin(?: profile| url| profile url)?",
    "github": r"github(?: profile| url| profile url)?",
    "website": r"(?:personal )?website(?: url)?",
    "resume": r"resume(?: cv)?|cv",
    "cover_letter": r"cover letter",
    "current_company": r"(?:current|most recent) (?:company|employer)",
    "current_title": r"current (?:job )?title",
    "pronouns": r"(?:(?:what are|please share) your )?(?:personal |preferred |gender )*pronouns",
    "how_heard": rf"(?:how|where) did you (?:first )?(?:hear|learn) about {_HEARD}(?: please select all that apply)?",
    "why_company": rf"why (?:{_CO}|do you want to (?:work (?:at|for)|join) {_CO})",
}
_PRIOR = (rf"have you (?:ever |previously )?{_WORKED}"
          rf"|(?:do you|are you) currently (?:or )?have you (?:ever |previously )?{_WORKED}")
_RESIDES = re.compile(r"(?:are you currently (?:located|based) in|do you (?:currently )?(?:live|reside) in)"
                      r" (?:the )?xx([a-z][a-z])")


def _rule_text(label: str, company: str) -> str:
    text = decode(label).replace("’", "'")
    text = re.sub(r"\((?:e\.?g\.?|i\.e\.|for example|such as)[^)]*\)", " ", text, flags=re.I)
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

def _direction_holds(proposed: Meaning, text: str) -> bool:
    """Whether the text's negations agree with the proposed polarity."""
    text = _NAMES.sub("", text)
    negations = 0
    if proposed.meaning == "authorized_without_sponsorship":
        text = _WITHOUT_SPONSOR.sub(" ", text)  # part of the meaning, not a reversal
    elif proposed.meaning == "needs_sponsorship":
        text, negations = _WITHOUT_SPONSOR.subn(" sponsorship ", text)
    negations += len(_NEGATION.findall(text))
    if _DOUBT.search(text) or negations > 1:
        return False
    return proposed.polarity == ("negative" if negations else "positive")


def guard(field: Field, proposed: Meaning) -> Meaning:
    """The proposal if it is safe to use for this field, else `UNKNOWN`. For cache, rule and AI alike."""
    kind = KINDS.get(proposed.meaning)
    if kind is None or not field.label.strip():
        return UNKNOWN
    text = decode(f"{field.label}\n{field.help}" if kind == "legal" else field.label)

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

    countries = named_countries(text)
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


# The only boxes an AI reading may tick, each with words the box's own text must have.
_AI_MAY_TICK = {
    "privacy_ack": re.compile(r"privacy|personal (?:data|information)|(?:collect|process)\w*\b.{0,80}\bdata\b", re.I | re.S),
    "truth_certification": re.compile(r"\btrue\b|\btruthful\b|\baccurate\b|complete information", re.I),
}
_NEVER_ON_AI_WORD = re.compile(
    r"arbitrat|\bwaiv|background|credit (?:check|report)|non[- ]?compet|marketing|promotion|\bmessag|\btexts?\b|\bSMS\b"
    r"|\bpartners?\b|third[- ]part|talent (?:community|pool|network)|future (?:opportunit|role|position|job)"
    r"|\bAI\b|artificial intelligence|\brecord", re.I)


def ai_may_agree(field: Field, meaning: Meaning) -> bool:
    """Whether a reading that came from the AI may tick a box or agree to something."""
    words = _AI_MAY_TICK.get(meaning.meaning)
    text = decode(f"{field.label}\n{field.help}")
    return bool(words and words.search(text) and not _NEVER_ON_AI_WORD.search(text))


def understand(field: Field, company: str, *, guarded: bool = True) -> Meaning:
    """The one meaning the rules give this field, or `UNKNOWN`. `guarded=False` is for measuring."""
    candidates = propose(field, company)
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
