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
