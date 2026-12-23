"""The applicant's facts, and the answers computed from them at run time. Nothing here is cached."""

import json
from dataclasses import dataclass
from pathlib import Path

from hireloop.types import Answer, Job, Meaning

_WORK_STATUS = ("work_authorized", "needs_sponsorship", "authorized_without_sponsorship")
_CONSENTS = ("privacy_ack", "truth_certification", "arbitration_agreement", "ai_policy_ack", "role_terms_ack",
             "marketing_opt_in", "talent_pool_opt_in", "message_opt_in")
# Facts about one employer, and which employer the profile's fact is about.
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

    def answer(self, meaning: Meaning, job: Job) -> Answer | MissingFact:
        """The answer to a meaning, only from a fact that is present."""
        name = meaning.meaning
        if name in _WORK_STATUS:
            return self._work(meaning, job)
        if meaning.country is not None:
            return MissingFact(f"{name} for one country")
        if name in _EMPLOYER and meaning.employer != _EMPLOYER[name]:
            return MissingFact(f"{name} about another employer")
        source = self.consents if name in _CONSENTS else self.facts
        value = source.get(name)
        if isinstance(value, bool):
            # A yes/no fact about a legal question is only usable when the polarity is known.
            if meaning.polarity is None and name not in _CONSENTS:
                return MissingFact(f"{name} without polarity")
            return _yes_no(value, meaning.polarity)
        if isinstance(value, str) and value:
            return _text(value)
        return MissingFact(name)

    def _work(self, meaning: Meaning, job: Job) -> Answer | MissingFact:
        country = job.country if meaning.country == "JOB" else meaning.country
        status = self.work_status.get(country)
        if status is None or meaning.polarity is None:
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
            value = authorized if meaning.when == "now" else None
        else:
            value = None if authorized is None or None in needs else authorized and not any(needs)
        if value is None:
            return MissingFact(f"{meaning.meaning} for {country}")
        return _yes_no(value, meaning.polarity)

    def book_answer(self, field_key: str, company: str) -> Answer | None:
        """A person's own saved answer to a custom or essay question at this company."""
        value = self.answer_book.get(f"{field_key}|{company}")
        return None if value is None else _text(value)


def load(path: Path | str) -> Profile:
    """Read a profile. Refused unless it says it is fictional."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("unknown profile schema")
    if data.get("fictional") is not True:
        raise ValueError("profile is not marked fictional")
    return Profile(data["id"], data["facts"], data["work_status"], data["consents"], data["answer_book"])
