"""Whether a page asks applicants not to use AI or automation to apply.

A sentence counts when it names AI or automation and forbids it to the applicant,
unless it speaks only of interviews or tests. The agent then stops before filling.
"""

import re

from hireloop.text import decode

_TOOL = re.compile(
    r"\bA\.?I\.?(?![\w.])|(?i:\bartificial intelligence\b|\bLLMs?\b|\bChatGPT\b|\bautomated (?:tools?|means|software|"
    r"systems?|agents?)\b|\bautomation\b|\bbots?\b)")
_FORBIDS = re.compile(
    r"(?i)(?<!we )(?<!we do )\b(?:do not|don't|refrain from|avoid) (?:us(?:e|ing)|rely(?:ing)? on)"
    r"|\bplease (?:do not|don't) submit\b"
    r"|\b(?:ask|request|require|expect)\b[^.]{0,60}\b(?:you|candidates?|applicants?)\b[^.]{0,20}"
    r"\b(?:not to|to not|don't|do not|refrain)\b"
    r"|\bapplicants?\b[^.]{0,30}\b(?:must|should|may) not\b|\byou (?:must|should|may) not\b"
    r"|\bwithout (?:the )?(?:use|help|assistance|aid) of\b|\bwithout (?:using )?AI\b"
    r"|\b(?:is|are) (?:strictly )?(?:prohibited|forbidden|not (?:permitted|allowed|accepted))\b"
    r"|\bin your own words,? (?:and )?(?:not|without)\b")
# Only about a later stage, unless the sentence also speaks of the application itself.
_LATER = re.compile(r"(?i)\b(?:interviews?|assessments?|take.?home|coding (?:test|exercise)|live coding)\b")
_APPLYING = re.compile(r"(?i)\bapplication process\b|\byour applications?\b|\bwhen (?:you )?apply|\bto apply\b"
                       r"|\byour (?:answers|responses|resume|cover letter)\b")


def request(text: str) -> str | None:
    """The first sentence that asks applicants not to use AI, else None."""
    text = decode(text).replace("’", "'")
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        sentence = " ".join(sentence.split())
        if _TOOL.search(sentence) and _FORBIDS.search(sentence) \
                and (_APPLYING.search(sentence) or not _LATER.search(sentence)):
            return sentence
    return None
