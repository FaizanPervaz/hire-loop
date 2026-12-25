"""The applicant's facts, and the answers computed from them at run time. Nothing here is cached."""

import json
import os
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

from hireloop import meanings
from hireloop import skills as skill_list
from hireloop import salary as pay
from hireloop.countries import country as country_of, country_name
from hireloop.text import normalise
from hireloop.types import Answer, Job, Meaning

_WORK_STATUS = ("work_authorized", "needs_sponsorship", "authorized_without_sponsorship")
# The European Union and the countries it shares free movement with.
_FREE_MOVEMENT = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO CH".split())
_CONSENTS = ("privacy_ack", "truth_certification", "arbitration_agreement", "ai_policy_ack", "role_terms_ack",
             "marketing_opt_in", "talent_pool_opt_in", "message_opt_in")
# Facts about one employer, and which employer the profile's fact is about.
# Exact option labels that say "my school is not on the list".
_NOT_LISTED = ("other", "other not listed", "not listed", "other school not listed")
_EMPLOYER_LISTS = {"prior_employment": "prior_employers", "prior_interview": "interviewed_companies",
                   "conflict_of_interest": "relative_companies"}
_SANCTIONED = frozenset(("CU", "IR", "KP", "SY"))
_CITIZEN = frozenset(("citizen", "citizens", "national", "nationals"))
_RESIDENT = frozenset(("resident", "residents", "residency", "located", "based"))
# The words a question may hold besides country names and still ask only where the person is from or lives.
_ASKS_WHERE_FROM = frozenset(
    "are you a an the currently citizen citizens national nationals resident residents residency of or and in "
    "located based ordinarily any following countries country one do hold please confirm is your have permanent".split())
_EMPLOYER = {"prior_employment": "this", "prior_interview": "this", "product_user": "this", "noncompete": "other"}


@dataclass(frozen=True)
class MissingFact:
    """The profile cannot answer. The run stops or leaves the field blank; it never guesses."""

    reason: str


def _yes_no(value: bool, polarity: str | None = "positive") -> Answer:
    said = value if polarity != "negative" else not value
    return Answer("yes", "Yes") if said else Answer("no", "No")


def _text(value: str) -> Answer:
    if value == "decline":
        return Answer("decline", "Decline to self-identify")
    return Answer(value.lower() if value.lower() in ("yes", "no") else value, value)


@dataclass(frozen=True)
class Profile:
    """One loaded profile."""

    id: str
    facts: dict
    work_status: dict
    consents: dict
    answer_book: dict
    skills: tuple = ()
    agreed: dict = field(default_factory=dict)  # consent text the person agreed to -> the date

    def answer(self, meaning: Meaning, job: Job, label: str = "", options: tuple = ()) -> Answer | MissingFact:
        """The answer to a meaning, only from a fact that is present.

        ``label`` names the skill of a skill question; ``options`` are the labels offered.
        """
        name = meaning.meaning
        if name == "phone_country" and options and (settled := self._phone_country(options)):
            return settled
        if name == "current_location" and (where := self._where()):
            return _text(where)
        if name in _LINKS and (services := _services(label)):
            return self._link_of(services)
        # A fact about one company is stated only about a company surely named: not even a profile-wide No.
        if about_one_company(name) and meaning.employer in (None, "this") and not company_words(job.company_name):
            return MissingFact(f"{name}: the page does not surely name the company")
        # The app cannot save an empty list: one confirmed complete and absent is empty.
        if name in _COMPANY_LISTS and (_COMPANY_LISTS[name] in self.facts
                                       or self.facts.get(f"{_COMPANY_LISTS[name]}_complete") is True):
            return self._at_company(meaning, job, _COMPANY_LISTS[name])
        if name == "address" and not self.facts.get("address"):
            return self._address()
        if name == "preferred_name":
            name = _name_part(label)
        if name in ("skill_experience", "skill_years"):
            return self._skill(meaning, label, options)
        if name == "how_heard":
            return self._first_offered(_named_in_brackets(self.facts.get(name), options), options, ("other",))
        if name == "pronouns":
            return self._first_offered(self.facts.get(name), options, ())
        if name == "willing_to_relocate" and meaning.country is not None and meaning.country not in self.work_status:
            return MissingFact(f"relocation to {meaning.country}")  # no right to work there is on file
        if name == "willing_to_relocate" and meaning.country is not None:
            value = self.facts.get(name)
            if not isinstance(value, bool) or meaning.polarity not in ("positive", "negative"):
                return MissingFact(name)
            return _yes_no(value, meaning.polarity)
        if name == "work_location" and meaning.country is None:
            return self._first_offered(self.facts.get(name), options, ())
        if name == "country_of_residence" and meaning.country is not None:
            held = self.facts.get(name)
            if not held or meaning.country in ("JOB", "SELECTED") or meaning.polarity not in ("positive", "negative"):
                return MissingFact(f"residence in {meaning.country}")
            return _yes_no(held == meaning.country, meaning.polarity)
        if name == "school":
            return self._first_offered(self.facts.get(name), options, _NOT_LISTED)
        if name == "citizenship":
            held = self.facts.get(name)
            held = [held] if isinstance(held, str) else list(held or [])
            if meaning.country is None and meaning.polarity is None and held:
                return _text(", ".join(held))
            if not held or meaning.country in (None, "JOB", "SELECTED") \
                    or meaning.polarity not in ("positive", "negative"):
                return MissingFact(f"citizenship of {meaning.country}")
            return _yes_no(meaning.country in held, meaning.polarity)
        if name == "state":
            named = meanings.named_countries(label) | ({meaning.country} - {None, "JOB", "SELECTED"})
            if named and self.facts.get("country_of_residence") not in named:
                return MissingFact("state: the question is about a country the person does not live in")
            meaning = replace(meaning, country=None)
        if name in _WORK_STATUS:
            return self._work(meaning, job)
        if name in _EMPLOYER_LISTS and _EMPLOYER_LISTS[name] in self.facts:
            return self._employer(meaning, job)
        if meaning.country is not None:
            return MissingFact(f"{name} for one country")
        if name in _EMPLOYER and meaning.employer != _EMPLOYER[name]:
            return MissingFact(f"{name} about another employer")
        if name == "sanctioned_country":
            return self._sanctioned(meaning, label)
        source = self.consents if name in _CONSENTS else self.facts
        value = source.get(name)
        if isinstance(value, bool):
            # A yes/no fact about a legal question is only usable when the polarity is known.
            if meaning.polarity not in ("positive", "negative"):
                return MissingFact(f"{name} without polarity")
            return _yes_no(value, meaning.polarity)
        if isinstance(value, str) and value:
            return _text(value)
        return MissingFact(name)

    def _sanctioned(self, meaning: Meaning, label: str) -> Answer | MissingFact:
        """The statement names four countries and says no more than that (arch).

        A question naming anything else goes by citizenship and residence; one with a word not read here (a
        region, "under sanctions") stays open.
        """
        words, named, at = re.findall(r"[a-z]+", label.lower()), set(), 0
        while at < len(words):
            for size in (3, 2, 1):
                phrase = " ".join(words[at:at + size])
                code = country_of(phrase) if len(phrase) > 2 else None
                if code and len(words[at:at + size]) == size:
                    named.add(code)
                    at += size
                    break
            else:
                if words[at] not in _ASKS_WHERE_FROM:
                    return MissingFact("sanctions: the question says more than which countries")
                at += 1
        if not named or meaning.polarity not in ("positive", "negative"):
            return MissingFact("sanctions: no country named")
        # A citizen is not a resident: each word of the question goes by its own detail.
        of, where = bool(_CITIZEN & set(words)), bool(_RESIDENT & set(words))
        if not (of or where):
            return MissingFact("sanctions: citizen or resident not said")
        said = self.facts.get("sanctioned_country")
        if said is False and named <= _SANCTIONED or said is True and of and where and named >= _SANCTIONED:
            return _yes_no(said, meaning.polarity)
        citizen = self.facts.get("citizenship")
        citizen = [citizen] if isinstance(citizen, str) else list(citizen or [])
        lives = self.facts.get("country_of_residence")
        if of and named & set(citizen) or where and lives in named:
            return _yes_no(True, meaning.polarity)
        if (citizen or not of) and (lives or not where):
            return _yes_no(False, meaning.polarity)
        return MissingFact("sanctions: citizenship or country of residence")

    def status_in(self, country: str | None) -> dict | None:
        """The right to work in one country, from what the person said; None when nothing they said settles it.

        Their own answers for that country win. Else being a citizen proves it, for that country and no other.
        Else their statement about every country they did not list says only that they need sponsorship. Between
        countries with free movement neither decides: it has exceptions.
        """
        if not country or country in ("JOB", "SELECTED"):
            return None
        if country in self.work_status:
            return self.work_status[country]
        held = self.facts.get("citizenship")
        held = [held] if isinstance(held, str) else list(held or [])
        if country in held:
            return {"authorized": True, "needs_sponsorship_now": False, "needs_sponsorship_future": False,
                    "for_good": True}  # a citizen's right does not run out
        if country in _FREE_MOVEMENT and _FREE_MOVEMENT & set(held):
            return None
        if self.facts.get("sponsorship_elsewhere") is True:
            return {"needs_sponsorship_now": True, "needs_sponsorship_future": True}
        return None

    def _work(self, meaning: Meaning, job: Job) -> Answer | MissingFact:
        country = job.country if meaning.country == "JOB" else meaning.country
        if meaning.country == "JOB" and not country:
            # The job's country and no other (arch F): several are answered only when each gives the same answer.
            if not job.countries:
                return MissingFact("work status: this page does not say in which country the job is")
            found = [self._work(replace(meaning, country=code), job) for code in job.countries]
            if all(isinstance(a, Answer) for a in found) and len({a.canonical for a in found}) == 1:
                return found[0]
            return MissingFact("work status: it differs between the countries of this job")
        status = self.status_in(country)
        if status is None or meaning.polarity not in ("positive", "negative"):
            return MissingFact(f"work status for {country}")
        times = {"now": ("now",), "future": ("future",), "now_or_future": ("now", "future")}.get(meaning.when)
        if times is None:
            return MissingFact(f"{meaning.meaning} for that time")
        needs = [status.get(f"needs_sponsorship_{t}") for t in times]
        authorized = status.get("authorized")
        if meaning.meaning == "needs_sponsorship":
            value = None if None in needs else any(needs)
        elif meaning.meaning == "work_authorized":
            # Authorization today says nothing about the future.
            value = authorized if meaning.when == "now" or status.get("for_good") else None
        else:
            # Needing sponsorship settles it by itself, also when nothing says whether they may work.
            value = False if True in needs else None if None in needs else authorized
        if value is None:
            return MissingFact(f"{meaning.meaning} for {country}")
        return _yes_no(value, meaning.polarity)

    def _employer(self, meaning: Meaning, job: Job) -> Answer | MissingFact:
        """In the person's list: yes. Not in it: no, only when the person says the list is complete."""
        key = _EMPLOYER_LISTS[meaning.meaning]
        company = company_words(job.company_name)  # no stated name = an open question, never a No
        if meaning.polarity not in ("positive", "negative") or not company \
                or meaning.employer not in (None, "this"):
            return MissingFact(f"{meaning.meaning} about another employer")
        names = [company_words(name) for name in self.facts[key]]
        listed = company in names  # compared whole: Acme is not Acme Health; near but not equal is asked
        near = any(set(company.split()) & set(name.split()) for name in names)
        if not listed and (near or self.facts.get(f"{key}_complete") is not True):
            return MissingFact(f"{meaning.meaning}: the list may not be complete")
        return _yes_no(listed, meaning.polarity)

    def _link_of(self, services: set[str]) -> Answer | MissingFact:
        """A link of the person whose address is one of these services; no other link stands in."""
        for name in _LINKS:
            held = self.facts.get(name)
            for url in held if isinstance(held, list) else str(held or "").split(", "):
                host = (urlsplit(url if "//" in url else f"https://{url}").hostname or "").lower()
                if url and not host.endswith((".github.io", ".gitlab.io")) and _site_name(host) in services:
                    return _text(url)
        return MissingFact(f"no link to {' or '.join(sorted(services))}")

    def fits_number(self, shown: str) -> bool:
        """Whether this is a country code that the person's own number starts with: then it is theirs."""
        number = str(self.facts.get("phone", "")).strip()
        code = re.search(r"\+(\d{1,4})\)?\s*$", shown)
        return bool(code and number.startswith("+") and re.sub(r"\D", "", number).startswith(code[1]))

    def country_choice(self, options: tuple) -> str | None:
        """The one label a country box gets, decided by its choices and the details, never by a saved or typed
        text. "" when none may be picked; None when the details have no say and the answer decides."""
        if any(re.search(r"\+\d{1,4}", o) for o in options):
            settled = self._phone_country(options)
            return settled.text if isinstance(settled, Answer) else "" if settled else None
        home = country_of(str(self.facts.get("country_of_residence", "")))
        hits = [o for o in options if home and country_of(o) == home]
        return hits[0] if len(hits) == 1 else None

    def _number(self) -> str:
        """The phone number with "00" written as "+"."""
        number = str(self.facts.get("phone", "")).strip()
        return "+" + number[2:] if number.startswith("00") else number

    def _phone_country(self, options: tuple) -> Answer | MissingFact | None:
        """The choice of a phone's country box, read from the choices: the code of the number decides; a number
        without a code, or a list of plain names, goes by the country the person lives in. A number whose
        code fits no choice, or several of which none is home, is never guessed. None: the stored value decides."""
        if found := self._dial_code(options):
            return found
        coded = [o for o in options if re.search(r"\+\d{1,4}", o)]
        if coded and self._number().startswith("+"):
            return MissingFact("phone_country: no one choice fits the number")
        home = country_of(str(self.facts.get("country_of_residence", "")))
        hits = [o for o in options if home and country_of(re.sub(r"\(?\+\d{1,4}\)?", " ", o).strip()) == home]
        return _text(hits[0]) if len(hits) == 1 else None

    def _dial_code(self, options: tuple) -> Answer | None:
        """The one offered country code that the person's own number starts with."""
        number = self._number()
        digits = re.sub(r"\D", "", number)
        if not number.startswith("+"):
            return None
        fits = [label for label in options if (code := re.search(r"\+(\d{1,4})", label)) and digits.startswith(code[1])]
        if len(fits) > 1:  # +1 is many countries: the one the person lives in
            home = country_of(str(self.facts.get("country_of_residence", "")))
            fits = [label for label in fits if home and country_of(re.sub(r"\(?\+\d{1,4}\)?", " ", label).strip()) == home]
        return _text(fits[0]) if len(fits) == 1 else None

    def _first_offered(self, wanted, options: tuple, otherwise: tuple) -> Answer | MissingFact:
        """The first true answer offered word for word, else an exact "other" option, else nothing."""
        wanted = [wanted] if isinstance(wanted, str) else list(wanted or [])
        if not wanted:
            return MissingFact("no fact")
        if not options:
            return _text(wanted[0])
        offered = {normalise(label, ""): label for label in options}
        for value in [*wanted, *otherwise]:
            if label := offered.get(normalise(value, "")):
                return _text(label)
        return MissingFact(f"{wanted[0]} is not offered")

    def _skill(self, meaning: Meaning, label: str, options: tuple) -> Answer | MissingFact:
        asked = skill_list.question(label)
        if asked is None or asked[0] != meaning.meaning:
            return MissingFact("not a question about one skill")
        skill = skill_list.find(self.skills, asked[1])
        if skill is None:
            return MissingFact(f"skill not listed: {asked[1]}")  # never a No
        if meaning.meaning == "skill_years" and skill.get("years") is None:
            return MissingFact(f"years of {asked[1]}")
        if meaning.meaning == "skill_experience":
            return MissingFact("polarity") if meaning.polarity is None else _yes_no(True, meaning.polarity)
        if skill.get("years") is None:
            return MissingFact(f"years of {asked[1]} not given")
        if not options:
            return _text(str(skill["years"]))
        option = skill_list.years_option(list(options), skill["years"])
        return _text(option) if option else MissingFact(f"no option for {skill['years']} years")

    def _at_company(self, meaning: Meaning, job: Job, listed: str) -> Answer | MissingFact:
        """Yes when this employer is on the list. No only when the list is complete and nothing comes near."""
        company = company_words(job.company_name)
        if meaning.employer != "this" or meaning.polarity not in ("positive", "negative") or not company:
            return MissingFact(f"{meaning.meaning} about that employer")
        names = [company_words(name) for name in self.facts.get(listed, [])]
        if company in names:
            return _yes_no(True, meaning.polarity)
        near = any(set(company.split()) & set(name.split()) for name in names)
        if self.facts.get(f"{listed}_complete") is True and not near:
            return _yes_no(False, meaning.polarity)
        return MissingFact(f"whether {job.company_name} is on the list")

    def _address(self) -> Answer | MissingFact:
        """One line from the parts the person gave; without a street and a city there is no address."""
        street, city = self.facts.get("street"), self.facts.get("city")
        if not street or not city:
            return MissingFact("address")
        code = self.facts.get("country_of_residence")
        state = str(self.facts.get("state") or "")
        if code != "US" and len(state) <= 3:
            state = ""  # a state's short form is how an address is written in the US only
        region = " ".join(str(part) for part in (state, self.facts.get("postal_code")) if part)
        return _text(", ".join(str(part) for part in (street, city, region, country_name(code)) if part))

    def place(self, typed: str = "") -> str:
        """Where the person lives, for a place box: what they just typed, with their country added when it names
        none, else the details."""
        if not typed:
            return self._where()
        code = self.facts.get("country_of_residence")
        if "," in typed or not code:
            return typed
        return f"{typed}, {country_name(country_of(str(code)) or code)}"

    def _where(self) -> str:
        """"City, region, country" from the details: a city alone names many places. What the person wrote
        as their location stays as it is when it already names a country."""
        written = str(self.facts.get("current_location") or "").strip()
        if written and country_of(written.rsplit(",", 1)[-1].strip()):
            return written
        city = written or str(self.facts.get("city") or "").strip()
        code = self.facts.get("country_of_residence")
        if not city or not code:
            return written
        parts = [city, str(self.facts.get("state") or "").strip(), country_name(country_of(str(code)) or code)]
        return ", ".join(part for i, part in enumerate(parts) if part and part not in parts[:i])

    def book_answer(self, field_key: str, company: str) -> Answer | None:
        """A person's own saved answer to a custom or essay question at this company."""
        value = kept_under(self.answer_book, field_key, company)
        return None if value is None else _text(value)


# The meaning about one employer, and the list of companies it is looked up in.
_COMPANY_LISTS = {"prior_employment": "prior_employers", "prior_interview": "interviewed_companies",
                  "conflict_of_interest": "relative_companies"}
LEGAL_FORMS = r"\b(?:inc|incorporated|llc|ltd|limited|gmbh|corp|corporation|co|plc|ag|sa|bv)\b"


def _named_in_brackets(wanted, options: tuple) -> list:
    """`wanted`, each value followed by the one option that lists it: "Social Media (LinkedIn, Facebook etc)"."""
    values = [wanted] if isinstance(wanted, str) else list(wanted or [])
    listed = {label: {normalise(item, "") for inside in re.findall(r"\(([^)]*)\)", label)
                      for item in re.split(r"[,/;]", inside)} for label in options}
    found = []
    for value in values:
        holding = [label for label, items in listed.items() if normalise(value, "") in items]
        found += [value, *holding] if len(holding) == 1 else [value]
    return found


def kept_under(table: dict, what: str, key: str):
    """``table["what|key"]``; else what was saved when the key still held the company's legal form.

    ``key`` is "<host>|<name without legal form>". Older profiles have "<host>|acme inc". New saves use ``key``.
    """
    found = table.get(f"{what}|{key}")
    host, bar, name = key.rpartition("|")
    if found is not None or not bar:
        return found
    start = f"{what}|{host}|"
    old = [value for saved, value in table.items()
           if saved.startswith(start) and company_words(saved[len(start):]) == name]
    return old[0] if len(old) == 1 else None  # "acme inc" and "acme gmbh": which one is unknown, so ask


def about_one_company(name: str) -> bool:
    return name in _COMPANY_LISTS or name in _EMPLOYER_LISTS or _EMPLOYER.get(name) == "this" \
        or name.split("_")[0] in ("referred", "referral")  # not "preferred_..."


def company_words(name: str) -> str:
    return " ".join(re.sub(LEGAL_FORMS, " ", normalise(name, "")).split())


def _name_part(label: str) -> str:
    """Which fact a preferred-name question asks for. Words in brackets explain; they do not ask."""
    asked = re.sub(r"\([^)]*\)?", " ", label).lower()
    if re.search(r"\bfull\b|\bfirst and last\b", asked):
        return "full_name"
    if re.search(r"\b(?:last|family|surname)\b", asked) and not re.search(r"\bfirst\b", asked):
        return "last_name"
    return "preferred_name"


# Facts the agent takes as a list; any other list is joined into one line.
_LINKS = ("linkedin", "github", "website", "other_links")
# Services a box may name, each with the part of a host that is that service. Not wordings of questions.
_SERVICES = {"linkedin": "linkedin", "github": "github", "gitlab": "gitlab", "twitter": "twitter x", "behance": "behance",
             "dribbble": "dribbble", "instagram": "instagram", "facebook": "facebook", "youtube": "youtube",
             "medium": "medium", "stackoverflow": "stackoverflow", "kaggle": "kaggle", "devpost": "devpost",
             "codepen": "codepen", "tiktok": "tiktok", "leetcode": "leetcode", "hackerrank": "hackerrank",
             "mastodon": "mastodon", "bluesky": "bsky", "scholar": "scholar"}
# A box that also asks for one of these takes any page of the person's.
_GENERAL = {"website", "portfolio", "other", "links", "site", "blog", "personal"}


def _site_name(host: str) -> str:
    """The part of a host that names the site: before the ending, never a subdomain."""
    for reserved in (".example.com", ".example.org", ".example.net", ".example", ".test"):
        if host.endswith(reserved):  # made-up addresses: what stands before the reserved ending
            host = host[: -len(reserved)] + ".invalid"
            break
    parts = host.split(".")[:-1]
    if len(parts) > 1 and parts[-1] in ("co", "com"):  # linkedin.co.uk
        parts.pop()
    if parts[:1] == ["scholar"] and parts[-1] == "google":  # scholar.google.com is Scholar, not Google's other pages
        return "scholar"
    return parts[-1] if parts else ""


def _services(label: str) -> set[str]:
    """The host parts a box asks for when it names a service and nothing more general."""
    words = re.findall(r"[a-z]+", label.lower().replace("stack overflow", "stackoverflow"))
    if _GENERAL & set(words):
        return set()
    if words and words[0] == "x" and set(words) <= {"x", "profile", "url", "handle", "link", "formerly", "twitter", "com"}:
        words = ["twitter"]
    return {part for word in words if word in _SERVICES for part in _SERVICES[word].split()}


_LIST_FACTS = ("relocation_places", "how_heard", "pronouns", "work_location", "prior_employers", "interviewed_companies",
               "relative_companies", "citizenship")
_VOLUNTARY = ("gender", "race_ethnicity", "veteran_status", "disability_status")


# Marks an answer lent to one application. A company name is normalised and can never hold "*".
LENT = "*run"


def salary_number(salary, choice, question: str, job_country: str | None) -> str | None:
    """The one figure for a number box from one salary line, or None (``salary.figure``)."""
    if not isinstance(salary, dict):
        return None
    found = pay.figure({"salary_range": salary}, choice, question, job_country)
    return found[0] if found else None


def load_real(path: Path | str) -> Profile:
    """Read a profile as the app saves it; the one way in. It may be a real person's: only the app's runs call this.

    ``fictional`` decides safety, never how the facts are read.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("fictional"), bool):
        raise ValueError("unknown profile schema")
    if not data["fictional"] and os.environ.get("CLAUDECODE"):
        raise ValueError("a real person's details are not used inside an AI coding session")
    facts = dict(data.get("facts", {}))
    for name, value in list(facts.items()):
        if isinstance(value, list) and name not in _LIST_FACTS:
            facts[name] = ", ".join(value)
    for name, line in (("salary_expectation", "salary_range"), ("salary_abroad", "salary_abroad_range"),
                       ("salary_other", "salary_other_range")):
        salary = facts.get(name)
        if isinstance(salary, dict):
            facts[line] = salary
            facts[name] = f"{salary['min']}-{salary['max']} {salary['currency']} per {salary['period']}"
    if facts.get("decline_voluntary"):
        # Declining is for what the person has not answered: a value they gave always wins.
        facts |= {name: "decline" for name in _VOLUNTARY if not facts.get(name)}
    if not facts.get("full_name") and facts.get("first_name") and facts.get("last_name"):
        facts["full_name"] = f"{facts['first_name']} {facts['last_name']}"
    for name in OWN_TEXTS:  # "xx" is no text: it stays in the box and never reaches a form
        if name in facts and junk(facts[name]):
            del facts[name]
    if not facts.get("preferred_name") and facts.get("first_name"):
        facts["preferred_name"] = facts["first_name"]
    if "willing_onsite" not in facts and facts.get("work_modes"):
        modes = facts["work_modes"].split(", ") if isinstance(facts["work_modes"], str) else facts["work_modes"]
        facts["willing_onsite"] = any(mode != "Remote" for mode in modes)
    return Profile(data["id"], facts, data.get("work_status", {}), data.get("consents", {}),
                   data.get("answer_book", {}), tuple(data.get("skills", ())), dict(data.get("agreed", {})))


OWN_TEXTS = ("how_i_use_ai", "proud_of", "looking_for")


def junk(text) -> bool:
    """Under ten letters, or one word repeated (the screen says the same: app.js)."""
    words = re.findall(r"[^\W\d_]+", str(text).lower())
    return sum(map(len, words)) < 10 or len(set(words)) < 2


def load(path: Path | str) -> Profile:
    """The same reading, refused unless the profile says it is fictional."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("unknown profile schema")
    if data.get("fictional") is not True:
        raise ValueError("profile is not marked fictional")
    return load_real(path)
