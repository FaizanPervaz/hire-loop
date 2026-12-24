"""A site that says it has restricted us: stop, say so, never try again by ourselves.

Nothing here works around a restriction: no help window, no retry, no other way in.
"""

UNREAD = "I could not read this page in time. Try again."
LOOKS_AGAIN = 10  # in one run, for all looks together: the same loaded page, 1 s apart; never a reload


class _Unknown:
    """The page could not be read: neither yes nor no. Asking it as a condition is a mistake and raises."""

    def __bool__(self):
        raise TypeError("an unread page is no answer: compare with UNKNOWN")

    def __repr__(self):
        return "UNKNOWN"


UNKNOWN = _Unknown()


class Unread(Exception):
    """The page stayed unreadable to the limit: nothing is filled or pressed, the person tries again."""


def settle(page, ask, left: list[int]):
    """``ask()`` until it is not UNKNOWN; ``left`` holds the looks still allowed, shared by all callers."""
    while (answer := ask()) is UNKNOWN:
        if not left[0]:
            raise Unread(UNREAD)
        left[0] -= 1
        page.wait_for_timeout(1000)
    return answer


_STATUS = (403, 429)
_WORDS = ("unusual activity", "unusual traffic", "automated activity", "automated requests", "automated access",
          "you have been blocked", "you have been rate limited", "access denied", "temporarily restricted",
          "access has been restricted", "too many requests")
_SHORT = 1500  # a block page says little; a job description says a lot
_OTHER_PAGE = ("a:has-text('Apply')",
               "button:has-text('Apply')")
_FILLABLE = "input:not([type=hidden]):not([type=button]):not([type=submit]), textarea, select"


def restriction(page, response=None):
    """The site's own words or status that say it has restricted us, else None; UNKNOWN when the page
    cannot be read now."""
    status = getattr(response, "status", None)
    if status in _STATUS:
        return f"the site answered {status}"
    try:  # a job page or a form may use these words about the job
        if any(page.locator(part).count() for part in (_FILLABLE, *_OTHER_PAGE)):
            return None
        if any("JobPosting" in said for said in page.locator('script[type="application/ld+json"]').all_text_contents()):
            return None
        text = page.locator("body").inner_text(timeout=2000).lower()
        if len(text) > _SHORT:
            return None
    except Exception:
        if page.is_closed():  # gone is not unread: the run ends at once
            raise
        return UNKNOWN
    return next((f"the page says \u201c{words}\u201d" for words in _WORDS if words in text), None)
