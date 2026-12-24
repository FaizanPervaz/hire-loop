"""Shared data formats (systemdesign §2-4). Dataclasses only, no logic."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Locator:
    """One way to find an element."""

    by: str
    value: str
    name: str | None = None


@dataclass(frozen=True)
class Option:
    """One offered choice."""

    label: str
    dom_id: str | None = None


@dataclass(frozen=True)
class Field:
    """A question on the page. It never holds what is typed in it."""

    key: str
    label: str
    control: str
    help: str = ""
    section: str = ""
    context: str | None = None
    required: bool = False
    unsure: bool = False  # required only because nothing says it is optional
    options: tuple[Option, ...] = ()
    options_complete: bool = True
    locators: tuple[Locator, ...] = ()
    frame: tuple[str, ...] = ()
    page: dict | None = None
    accept: str | None = None
    max_length: int | None = None
    occurrence: int = 0


@dataclass(frozen=True)
class Meaning:
    """What a question asks. Two questions are the same only if all five parts are equal."""

    meaning: str
    country: str | None = None
    when: str | None = None
    polarity: str | None = None
    employer: str | None = None
    # has_skill and located_in only: how the AI split the question, as JSON text.
    detail: str | None = None


@dataclass(frozen=True)
class Job:
    """The job applied to. `country` is None when the page does not state exactly one."""

    url: str
    site_type: str
    company: str
    job_id: str
    country: str | None = None
    company_name: str = ""  # as the page states it, or "" when it states none; never a piece of the address
    wording_name: str = ""  # the sure name, else a hint from the title or a known system's address: only
    #                         # to read "Have you worked at Acme?" as the same wording everywhere
    answer_key: str | None = None  # "<host>|<company name>": whose answer it is; None = not sure
    countries: tuple = ()  # every country the posting names, when all its places are known; else ()


@dataclass(frozen=True)
class Answer:
    """A computed answer: canonical is yes, no, decline, an ISO code or the text itself."""

    canonical: str
    text: str


IN_BROWSER = "in-browser"  # a person's reply: "I fill this one on the page"


@dataclass(frozen=True)
class Question:
    """A required field put to the person (systemdesign §12)."""

    field: Field
    why: str
    may_save: bool = False
    facts: tuple[str, ...] = ()
