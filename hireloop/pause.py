"""The help window: a portal wants a human (systemdesign §15).

The hidden page is closed first, so nothing of the application stands anywhere.
The window opens where the check stood; nothing is ever typed in it by our code, and
the page barrier is on. When a check that was seen is gone, or the person says done, its
cookies go to a new hidden browser and the window is closed.
"""

import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

from hireloop import signin
from hireloop.browser import HELP_BARRIER, signin_barrier
from hireloop.controls import Controls
from hireloop.restricted import UNKNOWN, restriction

WAIT_S = 600  # for the person to come, and again for them to finish
CLEAR_S = 3  # a check that was seen must stay gone this long
WARN_S = 120  # the line before a sign-in window closes
_CHECK_WORDS = ("are you a person", "are you human", "are you a human", "are you a robot", "verify you are human",
                "verify that you are human", "checking your browser", "i am not a robot", "i'm not a robot")


class Restricted(Exception):
    """The portal said in the help window that it has restricted us: the job ends there."""


def look(page):
    """"check", "account" (a password box) or "clear"; UNKNOWN for a page that cannot be read now."""
    try:
        if Controls(page).captcha_shown():
            return "check"
        if page.locator("input[type=password]").filter(visible=True).count():
            return "account"
        if not page.locator("input:not([type=hidden]):not([type=button]):not([type=submit]), textarea, select").count():
            text = page.locator("body").inner_text(timeout=2000).lower()
            if any(words in text for words in _CHECK_WORDS):
                return "check"
        return "clear"
    except Exception:  # a page on its way elsewhere, or too slow: that says nothing
        if page.is_closed():
            raise
        return UNKNOWN


def wall(page):
    """"check" for a check for humans, "account" for a password box, else None; UNKNOWN when not readable."""
    kind = look(page)
    if kind is UNKNOWN:
        return UNKNOWN
    return kind if kind in ("check", "account") else None


def _loaded(page) -> bool:
    try:
        return page.evaluate("document.readyState") == "complete"
    except Exception:
        return False


def _kept(context, urls) -> dict:
    """What goes on to the hidden browser: the cookies these addresses would get, and their own storage.

    Never those of other sites the window met, the check maker's included (arch G13).
    """
    urls = [url for url in urls if url]
    origins = {f"{parts.scheme}://{parts.netloc}" for parts in map(urlsplit, urls)}
    return {"cookies": context.cookies(urls),
            "origins": [o for o in context.storage_state()["origins"] if o["origin"] in origins]}


def _signed_in(context, page, url, channel, active, last, urls, at_window) -> dict | None:
    """Wait for the person to sign in. An unread page is never "signed in" (arch, addition 2)."""
    there = urlsplit(url)
    clear_since, warned = None, False
    while not page.is_closed():
        if channel.expect("go_on", 1):
            return _kept(context, urls)
        page.wait_for_timeout(200)
        said = restriction(page, last.get("response"))
        if said is not UNKNOWN and said:
            raise Restricted(said)
        here = urlsplit(page.url)
        back = said is not UNKNOWN and (here.netloc, here.path) == (there.netloc, there.path) \
            and look(page) == "clear" and _loaded(page) \
            and not page.locator("input[type=email], input[autocomplete=one-time-code]").filter(visible=True).count()
        clear_since = (clear_since or time.monotonic()) if back else None
        if clear_since and time.monotonic() - clear_since >= CLEAR_S:
            return _kept(context, urls)
        idle = time.monotonic() - active[0]
        if idle >= WAIT_S:  # ten minutes from the last key or click: mails take time (G12)
            return None
        if idle < WAIT_S - WARN_S:
            warned = False
        elif not warned:
            warned = True
            page.evaluate("""() => { const at = document.createElement('div'); at.textContent =
                'This window closes in two minutes unless you press a key or click.';
                at.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:2147483647;background:#ffe8a3;padding:10px';
                document.documentElement.appendChild(at); }""")
    return None


def help_window(browser, url: str, channel, log, why: str, at_window=None, job_urls=(), portal=None,
                folder=None) -> dict | None:
    """Wait for the person, then show them the page at ``url``, where the check stood.

    Returns the cookies and site storage, or None if they did not come or closed the window. A check counts
    as passed only when it was seen in this window and has then been gone for CLEAR_S on a loaded page, or
    the person says done. ``at_window`` stands for the person in tests: it gets the window's page, and the
    window is then not shown.

    With ``portal`` (the portal's own hosts) it is the window the person signs in in: its barrier is the
    sign-in one, the yes for this portal is asked once and kept in ``folder``, and it ends by itself only
    when the page of the wall is there again without a sign-in (G11); otherwise the person says done.
    """
    started = time.monotonic()
    channel.drop_waiting()  # before the card can show a button: a quick click is not lost
    signing = portal is not None
    host = (urlsplit(url).hostname or "").lower()
    first = signing and not signin.said_yes(folder, host)
    log.write("human_help", reason=why, need="signin" if signing else "check", waiting=True,
              **({"first": first} if signing else {}))
    ended = "nobody"  # for the card: nobody came or finished in time, or "closed": the window was closed
    try:
        answer = channel.expect(("show", "go_on"), WAIT_S)
        while signing and answer is not None and answer["do"] != "show":  # no window, nothing to be done with
            answer = channel.expect(("show", "go_on"), WAIT_S)
        if answer is None:
            return None
        if answer["do"] == "go_on":
            return {}
        if signing:  # "Show me" under the sentence is the person's yes for this portal (G3)
            signin.say_yes(folder, host)
        window = browser.browser_type.launch(headless=at_window is not None)
        try:
            context = window.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
            context.add_init_script(signin_barrier(portal) if signing else HELP_BARRIER)
            if not signing:
                context.add_init_script("window.__hireloopSeal()")  # no "Apply" is let through here at all
            active = [time.monotonic()]
            context.expose_binding("__hireloopActive", lambda source: active.__setitem__(0, time.monotonic()))

            def saw_field(source):  # every later document of this window starts without the permission
                context.add_init_script("window.__hireloopNoPost()")

            context.expose_binding("__hireloopSawField", saw_field)
            page = context.new_page()
            last = {}

            def answered(response):
                if response.request.is_navigation_request() and response.frame == page.main_frame:
                    last["response"] = response

            page.on("response", answered)
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            if signing:
                if at_window:
                    at_window(page)
                return _signed_in(context, page, url, channel, active, last, [url, *job_urls], at_window)
            seen = look(page) == "check"  # a check clicked at once was still seen
            page.wait_for_timeout(1500)
            seen, clear_since = seen or look(page) == "check", None
            if at_window:
                at_window(page)
            until = time.monotonic() + WAIT_S
            while time.monotonic() < until and not page.is_closed():
                if channel.expect("go_on", 1):
                    return _kept(context, [url, *job_urls])
                page.wait_for_timeout(200)
                said = restriction(page, last.get("response"))
                if said is UNKNOWN:  # nobody has read this page: it does not count as clear
                    clear_since = None
                    continue
                if said:
                    raise Restricted(said)
                kind = look(page)
                if kind == "check":
                    seen, clear_since = True, None
                elif seen and kind and _loaded(page):
                    clear_since = clear_since or time.monotonic()
                    if time.monotonic() - clear_since >= CLEAR_S:
                        return _kept(context, [url, *job_urls])
                else:
                    clear_since = None
            ended = "closed" if page.is_closed() else "nobody"
            return None
        except PlaywrightError:  # the window was closed under us
            ended = "closed"
            return None
        finally:
            window.close()
    finally:
        log.write("human_help", reason=why, waiting=False, ended=ended,
                  waited_ms=int((time.monotonic() - started) * 1000))
