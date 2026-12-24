"""A site that says it has restricted us: stop, say so, never try again by ourselves.

Nothing here works around a restriction: no help window, no retry, no other way in.
"""

_STATUS = (403, 429)
_WORDS = ("unusual activity", "unusual traffic", "automated activity", "automated requests", "automated access",
          "you have been blocked", "you have been rate limited", "access denied", "temporarily restricted",
          "access has been restricted", "too many requests")
_FILLABLE = "input:not([type=hidden]):not([type=button]):not([type=submit]), textarea, select"


def restriction(page, response=None) -> str | None:
    """The site's own words or status that say it has restricted us, else None."""
    status = getattr(response, "status", None)
    if status in _STATUS:
        return f"the site answered {status}"
    try:  # a page with a form on it may use these words about the job
        if page.locator(_FILLABLE).count():
            return None
        text = page.locator("body").inner_text(timeout=2000).lower()
    except Exception:
        return None
    return next((f"the page says \u201c{words}\u201d" for words in _WORDS if words in text), None)
