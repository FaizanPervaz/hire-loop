"""What a question asks: the fixed meaning list, key normalising, strict rules, do-not-reuse guard.

A rule must match the whole question, so an unexpected word gives `unknown`, never a guess.
"""

import html
import re
import unicodedata

from hireloop.types import Field, Meaning

_LIST = {
    "contact": "first_name last_name full_name preferred_name email phone phone_country address city state "
               "postal_code current_location country_of_residence linkedin github website other_links contact_preference",
    "document": "resume cover_letter",
    "work": "current_company current_title years_experience languages skills education",
    "logistics": "start_date notice_period salary_expectation willing_to_relocate willing_onsite work_location "
                 "preferred_office how_heard referral prior_employment prior_interview product_user additional_info",
    "legal": "work_authorized needs_sponsorship authorized_without_sponsorship authorized_countries visa_type "
             "visa_expiry sponsorship_type legal_name at_least_18 noncompete government_official "
             "government_official_relative government_employment conflict_of_interest export_control "
             "sanctioned_country citizenship permanent_residency criminal_record",
    "consent": "privacy_ack truth_certification arbitration_agreement ai_policy_ack role_terms_ack marketing_opt_in "
               "talent_pool_opt_in message_opt_in",
    "demographic": "gender pronouns race_ethnicity veteran_status disability_status accommodation",
    "essay": "why_company why_role experience_story",
    "open": "custom",
}
KINDS = {name: kind for kind, names in _LIST.items() for name in names.split()}
UNKNOWN = Meaning("unknown")

WORK_STATUS = frozenset({"work_authorized", "needs_sponsorship", "authorized_without_sponsorship"})
_COUNTRY_BOUND = WORK_STATUS | {"visa_type", "visa_expiry", "sponsorship_type"}

# Case-insensitive unless the pattern says otherwise: "US" must not match "tell us".
_COUNTRIES = {
    "US": r"(?i:\bunited states(?: of america)?\b)|\bU\.S\.(?:A\.)?|\bUSA?\b",
    "GB": r"(?i:\bunited kingdom\b)|\bU\.K\.|\bUK\b",
    **{code: rf"(?i:\b{name}\b)" for code, name in {
        "CA": "canada", "IE": "ireland", "IN": "india", "DE": "germany", "FR": "france", "AU": "australia",
        "NZ": "new zealand", "SG": "singapore", "JP": "japan", "CN": "china", "NL": "netherlands", "ES": "spain",
        "PT": "portugal", "IT": "italy", "PL": "poland", "SE": "sweden", "CH": "switzerland", "IL": "israel",
        "BR": "brazil", "MX": "mexico", "AR": "argentina", "CO": "colombia", "KR": "south korea", "PK": "pakistan",
        "AE": "united arab emirates",
    }.items()},
}
_REGION = re.compile(r"(?i:\b(?:europe|european union|emea|apac|latam|schengen)\b)|\bEU\b|\bEEA\b")
_NEGATION = re.compile(r"\b(?:not|no|never|unable|cannot|neither|nor)\b|n['’]t\b", re.I)


def _decode(text: str) -> str:
    return unicodedata.normalize("NFKC", html.unescape(text))


def normalise(label: str, company: str) -> str:
    """The key under which a question wording is saved."""
    text = re.sub(r"[{}]", " ", _decode(label).lower())
    text = re.sub(r"\(\s*(?:required|optional)\s*\)", " ", text)
    if company:
        text = re.sub(rf"(?<!\w){re.escape(company.lower())}(?!\w)", "{company}", text)
    return " ".join(re.sub(r"[^\w{}]|_", " ", text).split())


def _named(text: str) -> set[str]:
    return {code for code, pattern in _COUNTRIES.items() if re.search(pattern, text)}


# --- rules -----------------------------------------------------------------

_CO = r"\{company\}"
_JOB_REF = (r"(?:(?:country|location) (?:in which|where) (?:this|the) (?:job|role|position) is (?:located|based)"
            r"|country of employment|(?:country|location) of (?:this|the) (?:job|role|position)"
            r"|this (?:country|location))")
_SELECTED_REF = (r"(?:location|country|countries) (?:that )?(?:you (?:have )?)?selected"
                 r"(?: above| (?:in )+(?:your |the )?(?:previous|prior|last) (?:response|question|answer))?")


def _place(n: int, words: str = "in|within") -> str:
    return (rf"(?: (?:{words}) (?:the )?(?:(?P<c{n}>xx[a-z][a-z])|(?P<job{n}>{_JOB_REF})"
            rf"|(?P<sel{n}>{_SELECTED_REF})))?")


_AUTH = (r"(?:(?:are you|will you be) (?:legally )?(?:authorized|authorised|eligible|entitled|permitted|legally able)"
         rf" to (?:legally |lawfully )?work(?: for {_CO})?"
         r"|do you have (?:the |a )?(?:legal )?(?:right|authorization|authorisation) to work)")
_KIND_OF = r"(?:(?:visa|immigration|employment|employer|work) )*"
_ASK = r"(?:will|do|would) you (?:require|need)"
_LEGAL = {
    "work_authorized": [_AUTH + _place(1)],
    "needs_sponsorship": [
        rf"{_ASK} {_KIND_OF}sponsorship(?: from {_CO})?"
        r"(?: for (?:a |an )?(?:work |employment )?(?:visa|permit|authorization)(?: status)?)?"
        r"(?: to work)?" + _place(1, "in|within|for"),
        rf"{_ASK} {_CO} to sponsor (?:you )?(?:for )?(?:a |an )?(?:work |employment )?(?:visa|permit)"
        + _place(1, "in|within|for"),
    ],
    "authorized_without_sponsorship": [
        _AUTH + _place(1) + r" without (?:the need for |needing |requiring )?" + _KIND_OF + "sponsorship"
        + _place(2),
    ],
}
_PLAIN = {
    "first_name": r"(?:legal )?(?:first|given) name",
    "last_name": r"(?:legal )?(?:last|family) name|(?:legal )?surname",
    "full_name": r"(?:full )?(?:legal )?name",
    "preferred_name": r"(?:what is your )?preferred (?:first )?name",
    "email": r"email(?: address)?",
    "phone": r"phone(?: number)?",
    "current_location": r"(?:current )?location(?: city)?|where are you (?:currently )?(?:located|based)",
    "country_of_residence": r"country of residence|(?:what|which) country do you (?:currently )?(?:reside|live) in"
                            r"|(?:please )?select the country where you (?:currently )?(?:reside|live)",
    "linkedin": r"linkedin(?: profile| url| profile url)?",
    "github": r"github(?: profile| url| profile url)?",
    "website": r"(?:personal )?(?:website|portfolio)(?: url)?",
    "resume": r"resume(?: cv)?|cv",
    "cover_letter": r"cover letter",
    "current_company": r"current (?:company|employer)",
    "current_title": r"current (?:job )?title",
    "how_heard": rf"how did you (?:first )?hear about (?:us|{_CO}|this (?:job|role|position|opportunity))",
    "prior_employment": rf"have you (?:ever |previously )?(?:been employed (?:by|at)|worked (?:for|at)) {_CO}"
                        r"(?: before| in the past)?",
    "why_company": rf"why (?:{_CO}|do you want to (?:work (?:at|for)|join) {_CO})",
}
_PRIOR = {"prior_employment": Meaning("prior_employment", None, "past", "positive", "this")}


def _rule_text(label: str, company: str) -> str:
    text = _decode(label).replace("’", "'")
    text = re.sub(r"\((?:e\.?g\.?|i\.e\.|for example|such as)[^)]*\)", " ", text, flags=re.I)
    text = text.replace("(s)", "").replace("n't", " not")
    for code, pattern in _COUNTRIES.items():
        text = re.sub(pattern, f" xx{code.lower()} ", text)
    return normalise(text, company)


def _legal_candidates(text: str) -> list[Meaning]:
    both = r"\b(?:now|currently) or (?:at any time )?in the future\b"
    later = r"\bin the future\b"
    today = r"\b(?:now|currently)\b"
    when = None
    for value, pattern in (("now_or_future", both), ("future", later), ("now", today)):
        if re.search(pattern, text):
            when = value
            break
    bare = " ".join(re.sub(f"{both}|{later}|{today}", " ", text).split())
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
            default = "now_or_future" if name == "needs_sponsorship" else "now"
            found.append(Meaning(name, country, when or default, "positive", "this" if sponsor else None))
            break
    return found


def propose(field: Field, company: str) -> list[Meaning]:
    """Every meaning a rule reads in the label. Unchecked: see `guard`."""
    text = _rule_text(field.label, company)
    plain = [_PRIOR.get(name, Meaning(name)) for name, pattern in _PLAIN.items() if re.fullmatch(pattern, text)]
    return plain + _legal_candidates(text)


# --- guard -----------------------------------------------------------------

def guard(field: Field, proposed: Meaning) -> Meaning:
    """The proposal if it is safe to use for this field, else `UNKNOWN`. For cache, rule and AI alike."""
    kind = KINDS.get(proposed.meaning)
    if kind is None or not field.label.strip():
        return UNKNOWN
    text = _decode(f"{field.label}\n{field.help}" if kind == "legal" else field.label)

    sponsorship = re.search(r"sponsor|\bvisas?\b", text, re.I)
    if proposed.meaning == "work_authorized" and sponsorship:
        return UNKNOWN
    if proposed.meaning in ("needs_sponsorship", "authorized_without_sponsorship") and not sponsorship:
        return UNKNOWN
    if proposed.meaning == "needs_sponsorship" and re.search(
            r"(?:authori[sz]ed|eligible|entitled|permitted) to (?:\w+ )?work", text, re.I):
        return UNKNOWN

    countries = _named(text)
    if len(countries) > 1 or (countries and proposed.country not in countries):
        return UNKNOWN
    if proposed.meaning in _COUNTRY_BOUND:
        if proposed.country is None or _REGION.search(text):
            return UNKNOWN
    if proposed.country == "SELECTED" and not field.context:
        return UNKNOWN

    negated = bool(_NEGATION.search(re.sub(r"\bnon[- ]", "", text, flags=re.I)))
    if proposed.polarity == ("positive" if negated else "negative"):
        return UNKNOWN
    if proposed.meaning in WORK_STATUS and (proposed.when is None or proposed.polarity is None):
        return UNKNOWN
    yes_no = {o.label.strip().lower() for o in field.options} == {"yes", "no"}
    if kind == "legal" and yes_no and proposed.polarity is None:
        return UNKNOWN
    return proposed


def understand(field: Field, company: str, *, guarded: bool = True) -> Meaning:
    """The one meaning the rules give this field, or `UNKNOWN`. `guarded=False` is for measuring."""
    candidates = propose(field, company)
    if len(candidates) != 1:
        return UNKNOWN
    return guard(field, candidates[0]) if guarded else candidates[0]
