"""Our own Chromium with a fresh profile."""

from contextlib import contextmanager
from typing import Iterator

from playwright.sync_api import Page, sync_playwright


SUBMIT_BARRIER = """
(() => {
  const blocked = () => { window.__hireloopBlockedSubmits = (window.__hireloopBlockedSubmits || 0) + 1; };
  window.addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation(); blocked(); }, true);
  HTMLFormElement.prototype.submit = blocked;
  HTMLFormElement.prototype.requestSubmit = blocked;
})();
"""


@contextmanager
def open_page(headed: bool = False) -> Iterator[Page]:
    """Yield a page in a new browser context: no cookies, no history, nothing of the user's.

    Every document gets the script that cancels form submission.
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            context.add_init_script(SUBMIT_BARRIER)
            yield context.new_page()
        finally:
            browser.close()
