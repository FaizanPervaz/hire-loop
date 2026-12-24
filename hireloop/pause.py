"""The help window: a portal wants a human (systemdesign §15).

The hidden page is closed first, so nothing of the application stands anywhere.
The window opens at the job's link; nothing is ever typed in it by our code, and
the page barrier is on. When the check is gone, or the person says done, its
cookies go to a new hidden browser and the window is closed.
"""

import time

from hireloop.browser import SUBMIT_BARRIER
from hireloop.controls import Controls

WAIT_S = 600  # for the person to come, and again for them to finish
_CHECK_WORDS = ("are you a person", "are you human", "are you a human", "are you a robot", "verify you are human",
                "verify that you are human", "checking your browser", "i am not a robot", "i'm not a robot")


def wall(page) -> str | None:
    """"check" for a check for humans, "account" for a password box, else None."""
    try:
        if Controls(page).captcha_shown():
            return "check"
        if page.locator("input[type=password]").filter(visible=True).count():
            return "account"
        if not page.locator("input:not([type=hidden]):not([type=button]):not([type=submit]), textarea, select").count():
            text = page.locator("body").inner_text(timeout=2000).lower()
            if any(words in text for words in _CHECK_WORDS):
                return "check"
    except Exception:  # a page on its way elsewhere shows no wall yet
        pass
    return None


def help_window(browser, url: str, channel, log, why: str, at_window=None) -> dict | None:
    """Wait for the person, then show the page to them. The cookies and site storage, or None if they did not come.

    ``at_window`` stands for the person in tests: it gets the window's page, and the window is then not shown.
    """
    started = time.monotonic()
    channel.drop_waiting()  # before the card can show a button: a quick click is not lost
    log.write("human_help", reason=why, need="check", waiting=True)
    try:
        answer = channel.expect(("show", "go_on"), WAIT_S)
        if answer is None:
            return None
        if answer["do"] == "go_on":
            return {}
        window = browser.browser_type.launch(headless=at_window is not None)
        try:
            context = window.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
            context.add_init_script(SUBMIT_BARRIER)
            context.add_init_script("window.__hireloopSeal()")  # no "Apply" is let through here at all
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(1500)
            if at_window:
                at_window(page)
            until = time.monotonic() + WAIT_S
            while time.monotonic() < until and not page.is_closed():
                if channel.expect("go_on", 1) or (page.wait_for_timeout(200) or wall(page) is None):
                    return context.storage_state()
            return None
        finally:
            window.close()
    finally:
        log.write("human_help", reason=why, waiting=False, waited_ms=int((time.monotonic() - started) * 1000))
