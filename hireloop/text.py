"""Page wording made comparable. Imports nothing of ours, so any module may use it."""

import html
import re
import unicodedata


def decode(text: str) -> str:
    """HTML entities decoded, then Unicode NFKC."""
    return unicodedata.normalize("NFKC", html.unescape(text))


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
