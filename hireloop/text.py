"""Page wording made comparable. Imports nothing of ours, so any module may use it."""

import html
import re
import unicodedata


def decode(text: str) -> str:
    """HTML entities decoded, then Unicode NFKC."""
    return unicodedata.normalize("NFKC", html.unescape(text))


def composed(value):
    """Text as it is compared: one Unicode form and one kind of line end. Anything else is unchanged."""
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value.replace("\r\n", "\n"))
    if isinstance(value, list):
        return [composed(item) for item in value]
    return value


def normalise(label: str, company: str) -> str:
    """The key under which a question wording is saved."""
    text = re.sub(r"[{}]", " ", decode(label).lower())
    text = re.sub(r"\(\s*(?:required|optional)\s*\)", " ", text)
    if company:
        text = re.sub(rf"(?<!\w){re.escape(company.lower())}(?!\w)", "{company}", text)
    return " ".join(re.sub(r"[^\w{}]|_", " ", text).split())


_REFERS_BACK = re.compile(r"\bif (?:yes|so)\b|\babove\b|\bprevious response\b|\byou(?: have)? selected\b", re.I)


def refers_back(label: str) -> bool:
    """Whether a label points at an earlier question."""
    return bool(_REFERS_BACK.search(decode(label)))


# What an empty box shows, when that is the whole label.
_PLACEHOLDER = re.compile(r"(?:please )?(?:select|choose)(?: one| an option)?|type(?: your answer)? here|start typing"
                          r"|search|enter|(?:dd|mm|yyyy)(?: (?:dd|mm|yyyy))+")


def is_question(label: str, options: list[str]) -> bool:
    """False for a label that only answers: empty, yes, no, other, or one of the field's own options.

    Such a label means the question text was not read. It gets no meaning, from anyone, and is never
    saved: every company's "Yes" would share it.
    """
    key = normalise(label, "")
    if _PLACEHOLDER.fullmatch(key) or (key.startswith("enter") and label.rstrip().endswith(("...", "…"))):
        return False
    return key not in {"", "yes", "no", "other", "yes no"} and key not in {normalise(o, "") for o in options}


# Wording about work status, law, consent, or the person: never saved and never bought on a known site.
_LAW_AND_PERSON = (
    # work status
    r"authori[sz]\w*|sponsor\w*|visas?|immigration|citizen\w*|nationality|permits?|green card|residen\w*"
    r"|eligib\w*|right to work|work status"
    # law
    r"|legal\w*|laws?|lawsuit|court|non.?compet\w*|non.?solicit\w*|agreements?|contracts?|government|officials?"
    r"|sanction\w*|export|restrict\w*|obligat\w*"
    # consent
    r"|consent\w*|agree\w*|acknowledg\w*|certif\w*|attest\w*|confirm\w*|accept\w*|privacy|polic(?:y|ies)|terms"
    r"|record(?:ed|ing)?|opt.?(?:in|out)|subscribe|contact you|messages?|sms|whatsapp"
    # personal characteristics, relatives
    r"|gender|sex\w*|race|racial|ethnic\w*|hispanic|latin[oax]|veterans?|military|disabilit\w*|disabled|pronouns?"
    r"|transgender|orientation|lgbt\w*|age|years old|18|birth\w*|religio\w*|marital|married|pregnan\w*|identify"
    r"|relatives?|family|related|spouse|partner|friends?|relationship|household|refer\w*|know anyone"
    # health, criminal record, clearance
    r"|health\w*|medical|accommodat\w*|vaccin\w*|covid|drug\w*|convict\w*|felony|misdemeano\w*|crim\w*|arrest\w*"
    r"|background check|clearance"
)
_AI = r"|artificial intelligence|llms?|chatgpt|automated|generative"
# another question, or pay
_OTHER_OR_PAY = (r"|if (?:yes|no|so|other)|above|previous\w*|following|below|listed|salary|pay|compensation|rate|wages?"
                 r"|bonus(?! if\b| points\b)|equity|range")
# this role and its place: what a question about a skill or about where the person lives is made of
_JOB_WORDS = (r"|roles?|positions?|jobs?|locations?|offices?|city|on.?sites?"
              r"|(?:this|our|the|your|which)(?: \w+)? sites?|teams?")
_UPPER = r"|\b(?:AI|A\.I\.|OPT|CPT)\b"


def _words_of(words: str) -> re.Pattern:
    return re.compile(r"(?i:\b(?:" + words + r")\b)" + _UPPER)


SENSITIVE = _words_of(_LAW_AND_PERSON + _AI + _OTHER_OR_PAY + _JOB_WORDS)
# What bars a question from being proven from the CV or the place the person lives (meanings.guard).
NEVER_PROVEN = _words_of(_LAW_AND_PERSON + _AI + _OTHER_OR_PAY)
# Only what may be about law, consent or the person: words about the job or AI ("role", "office", "LLM") are no reason to say so.
LEGAL_OR_PERSONAL = re.compile(r"(?i:\b(?:" + _LAW_AND_PERSON + r")\b)|\b(?:OPT|CPT)\b")


def wording_may_be_saved(label: str, help_text: str = "") -> bool:
    """Whether a wording is ordinary: nothing about work, law, consent or the person, and it stands alone."""
    return not (SENSITIVE.search(decode(f"{label}\n{help_text}")) or refers_back(label))


def may_be_saved(label: str, help_text: str, meaning: str, kind: str | None) -> bool:
    """The one rule for keeping a person's typed answer: an ordinary wording of an unlisted or essay question."""
    return (meaning in ("custom", "unknown") or kind == "essay") and wording_may_be_saved(label, help_text)
