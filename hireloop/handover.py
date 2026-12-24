"""The person sends it themselves (ini-51r.42): the door, the hand-over, and what can be told afterwards.

From the hand-over on nothing here acts on the page. The controls refuse (``Controls.shut``), the window's
barrier lets a sending through only after a real hand (``browser.send_barrier``), and this module listens.
"sent" is said only when it was seen three ways; anything unclear is "cannot tell".
"""

import json
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError

from hireloop.controls import Controls

SENT, NOT_SENT, CANNOT_TELL = "sent", "not sent", "cannot tell"
WAIT_S = 1800  # the window is closed for the person after this long
CONFIRMATIONS = ("thank you for applying", "thank you for your application", "application received",
                 "application submitted", "application has been received", "application has been submitted",
                 "we have received your application", "we've received your application")
# The hosts a system's own forms send to, beside the form's host.
SYSTEM_HOSTS = {"greenhouse": ("greenhouse.io",), "lever": ("lever.co",), "ashby": ("ashbyhq.com",),
                "workable": ("workable.com",), "teamtailor": ("teamtailor.com",)}
_LOCAL = ("127.0.0.1", "localhost")
_STILL_A_FORM = "input[type=email], input[type=file], textarea, input[type=submit], button[type=submit]"


def job_key(url: str) -> str:
    """One application: the address without its query or fragment."""
    parts = urlsplit(url)
    return f"{parts.hostname}{parts.path.rstrip('/')}"


def may_release(url: str, profile_path, private: bool) -> bool:
    """Only a real person's own profile, or a form on this PC (H12). Anything unknown refuses."""
    host = urlsplit(url or "").hostname
    if not host:
        return False
    try:
        profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    return host in _LOCAL or bool(private) and profile.get("fictional") is False


def new_token() -> str:
    return secrets.token_hex(16)


class Nobody:
    """Nobody types while the form is filled again (H2, H3): a question stays open for the person."""

    def ask(self, batch):
        return [None] * len(batch)

    def saved(self, field, key):
        return None

    def may_save(self, field, meaning):
        return False

    def wait_in_browser(self, questions):
        return None


class Record:
    """What happened after the hand-over, beside the run's own log, which is closed by then."""

    def __init__(self, runs_dir, run_id: str):
        self.path = Path(runs_dir) / run_id / "sending.jsonl"

    def write(self, **fields) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}) + "\n")


def may_open_window(outcome: str, reason: str | None) -> bool:
    """A restriction, a check or a form that was not filled: no window (H5)."""
    reason = reason or ""
    if any(word in reason for word in ("restriction", "captcha", "account wall")):
        return False
    return outcome != "failed" or reason.startswith(("checks failed", "lost after filling"))


class Ear:
    """What can be heard after the hand-over. It never reads a body and keeps no address (H14)."""

    def __init__(self, host: str, site_type: str | None = None):
        self.hosts = (host, *SYSTEM_HOSTS.get(site_type or "", ()))
        self.hands, self.sends = 0, 0
        self.after_hand: list[tuple[str, str, int]] = []  # (method, host, status) of what left after a hand
        self.navigated = False

    def hand(self, what: str) -> None:
        if what == "sending":
            self.sends += 1
        else:
            self.hands += 1

    def heard(self, method: str, url: str, status: int, navigation: bool) -> None:
        if method in ("GET", "HEAD", "OPTIONS"):
            return
        self.navigated = self.navigated or navigation
        if self.hands:
            self.after_hand.append((method, urlsplit(url).hostname or "", status))

    def answered(self) -> bool:
        """Whether the form's host or its system took something sent after a hand."""
        return any(status < 400 and any(host == own or host.endswith("." + own) for own in self.hosts)
                   for _, host, status in self.after_hand)

    def state(self, confirmed: bool) -> str:
        """``confirmed``: the form is gone and the page says so in words this knows."""
        if self.answered() and confirmed:
            return SENT
        if not self.after_hand and not self.sends and not self.navigated:
            return NOT_SENT
        return CANNOT_TELL


def confirmed(page) -> bool:
    """The form is gone and a known sentence stands there. Read only; no AI (H7)."""
    try:
        said, form = "", False
        for frame in page.frames:
            form = form or frame.locator(_STILL_A_FORM).filter(visible=True).count() > 0
            said += " " + " ".join(frame.locator("body").inner_text(timeout=1000).lower().split())
        return not form and any(words in said for words in CONFIRMATIONS)
    except PlaywrightError:  # a page on its way elsewhere says nothing yet
        return False


def _in_every_frame(page, script: str, argument=None) -> None:
    for frame in page.frames:
        try:
            frame.evaluate(script, argument)
        except PlaywrightError:  # a frame that is gone holds no button
            pass


def hand_over(page, url: str, token: str, log, site_type: str | None = None, at_window=None) -> str:
    """Shut our own hand, open the button to the person's, and listen until they close the window.

    ``at_window`` stands for the person in tests: it gets the page, and the call returns after it.
    """
    Controls(page).shut()
    ear = Ear(urlsplit(url).hostname or "", site_type)
    context = page.context

    def on_response(response):
        request = response.request
        if request.resource_type in ("document", "xhr", "fetch"):
            ear.heard(request.method, request.url, response.status, request.is_navigation_request())
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                log.write(state="answered", method=request.method,
                          host=urlsplit(request.url).hostname, status=response.status)

    context.expose_binding("__hireloopHand", lambda source, what: ear.hand(what))
    context.on("response", on_response)
    arm = "t => { if (window.__hireloopArm) window.__hireloopArm(t) }"
    page.on("domcontentloaded", lambda _: _in_every_frame(page, arm, token))  # a next page of the form
    _in_every_frame(page, arm, token)
    log.write(state="handed over")
    said, heard, done = NOT_SENT, 0, False
    try:
        if at_window:
            at_window(page)
        until = time.monotonic() + (0 if at_window else WAIT_S)
        while True:
            page.wait_for_timeout(500)
            if not done and len(ear.after_hand) != heard:
                heard = len(ear.after_hand)
                page.wait_for_timeout(1500)
                done = ear.answered() and confirmed(page)
                if done:
                    _in_every_frame(page, "() => window.__hireloopShut && window.__hireloopShut()")
                else:  # the form is still there: the person may correct it and press again (H10)
                    _in_every_frame(page, arm, token)
            said = ear.state(done)
            if time.monotonic() >= until or page.is_closed():
                break
    except PlaywrightError:  # the window was closed under us
        said = ear.state(done)
    log.write(state=said)
    return said
