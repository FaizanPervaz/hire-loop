"""The person sends it themselves (ini-51r.42): the door, the hand-over, and what can be told afterwards.

From the hand-over on nothing here acts on the page. The controls refuse (``Controls.shut``), the window's
barrier lets a sending through only after a real hand (``browser.send_barrier``), and this module listens.
"sent" is said only when it was seen three ways; anything unclear is "cannot tell".
"""

import json
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from playwright.sync_api import Error as PlaywrightError

from hireloop.controls import Controls

SENT, NOT_SENT, CANNOT_TELL = "sent", "not sent", "cannot tell"
PRESSED = "pressed, nothing left"  # as good as not sent, but "you did not press" would be untrue
WAIT_S = 1800  # without a hand or a key for this long, the window is closed
WARN_S = 120
CONFIRMATIONS = ("thank you for applying", "thank you for your application", "application received",
                 "application submitted", "application has been received", "application has been submitted",
                 "we have received your application", "we've received your application")
# The hosts a system's own forms send to, beside the form's host.
SYSTEM_HOSTS = {"greenhouse": ("greenhouse.io",), "lever": ("lever.co",), "ashby": ("ashbyhq.com",),
                "workable": ("workable.com",), "teamtailor": ("teamtailor.com",)}
_LOCAL = ("127.0.0.1", "localhost")
# A button in a form with no type submits it too: the commonest kind of all.
_STILL_A_FORM = "input[type=email], input[type=file], textarea, input[type=submit], button[type=submit], form button:not([type])"
_A_FORM = f"form, {_STILL_A_FORM}, input:not([type=hidden]), select"  # where the person may have to press


_TRACKING = re.compile(r"utm_.*|src|source|ref|referrer|gh_src|lever-source|trk", re.I)


def job_key(url: str, job: dict | None = None) -> str:
    """One application under all its links: system, company and job number when the run read them.

    Without them: the address less tracking parameters and less a last step that only opens the form.
    """
    if job and job.get("company") and job.get("job_id"):
        return f"{job.get('site_type')}:{job['company']}:{job['job_id']}".lower()
    parts = urlsplit(url)
    path = re.sub(r"/(?:apply|application|applications/new)$", "", parts.path.rstrip("/"), flags=re.I)
    kept = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.fullmatch(k))
    return f"{parts.hostname}{path}" + (f"?{urlencode(kept)}" if kept else "")


def job_keys(url: str, job: dict | None = None) -> list[str]:
    """Every key this application is known by. The system's name can change between two runs (an address of
    a company's own is recognised only once its page marks are known), so both are written and both asked."""
    return list(dict.fromkeys([job_key(url, job), job_key(url)]))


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
    if any(word in reason for word in ("restriction", "captcha", "account wall", "stopped by the person",
                                       "you closed the window")):
        return False
    return outcome != "failed" or reason.startswith(("checks failed", "lost after filling"))


class Ear:
    """What can be heard after the hand-over. It never reads a body and keeps no address (H14)."""

    def __init__(self, hosts=(), site_type: str | None = None):
        self.hosts = (*hosts, *SYSTEM_HOSTS.get(site_type or "", ()))
        self.hands, self.sends = 0, 0
        self.to_form = 0  # requests carrying something to the form's hosts, hand or no hand
        self.left = 0  # requests that carry something, after a hand
        self.waiting = 0  # of those to the form's own hosts, not yet answered
        self.answers: list[tuple[str, int]] = []  # (host, status) from the form's own hosts, after a hand
        self.navigated = False

    def own(self, url: str) -> bool:
        host = urlsplit(url).hostname or ""
        return any(host == own or host.endswith("." + own) for own in self.hosts)

    def hand(self, what: str) -> None:
        if what == "sending":
            self.sends += 1
        elif what == "socket":
            self.socket_frame()
        else:
            self.hands += 1

    def socket_opened(self) -> None:
        if self.hands:  # its address can carry what was typed
            self.left += 1

    def socket_frame(self) -> None:
        """A frame sent after a hand, also on a socket opened before it. Its content is not read."""
        if self.hands:
            self.left += 1

    def leaves(self, method: str, url: str, navigation: bool) -> None:
        """Whatever kind of request it is (a beacon, a picture, a script, a fetch): can it carry the form?

        A method with a body counts, whatever the host. A GET with a query counts after a hand, and to the
        form's own hosts also without one (or every tracking picture would make "cannot tell").
        """
        body = method not in ("GET", "HEAD", "OPTIONS")
        if not body and not urlsplit(url).query:
            return
        self.navigated = self.navigated or navigation and body
        self.to_form += self.own(url)  # a page may send by its own fetch, also on Enter in a box
        if self.hands:
            self.left += 1
            self.waiting += body and self.own(url)  # only these are answered for in heard()
        elif body:
            self.left += 1

    def heard(self, method: str, url: str, status: int | None) -> None:
        """``status`` None: it failed on the way, which says nothing about whether it arrived."""
        if method in ("GET", "HEAD", "OPTIONS") or not self.hands or not self.own(url):
            return
        self.waiting = max(0, self.waiting - 1)
        if status is not None:
            self.answers.append((urlsplit(url).hostname, status))

    def answered(self) -> bool:
        """Whether the form's host or its system took something sent after a hand."""
        return any(status < 400 for _, status in self.answers)

    def state(self, confirmed: bool, form_stands: bool = True) -> str:
        """``confirmed``: the form is gone and the page says so in words this knows.

        "not sent" only if nothing at all went to the form's hosts and the form still stands; a confirmation
        or a vanished form with no hand is "cannot tell". The person would apply twice on a wrong "not sent".
        """
        if self.answered() and confirmed:
            return SENT
        if confirmed or not form_stands or self.to_form or self.left or self.sends or self.navigated:
            return CANNOT_TELL
        return PRESSED if self.hands else NOT_SENT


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


def _in_every_frame(page, script: str) -> None:
    for frame in page.frames:
        try:
            frame.evaluate(script)
        except PlaywrightError:  # a frame that is gone holds no button
            pass


def form_frames(page, what: str = _A_FORM) -> list:
    """The frames that hold the form now."""
    found = []
    for frame in page.frames:
        try:
            if frame.locator(what).count():
                found.append(frame)
        except PlaywrightError:
            pass
    return found


def hand_over(page, token: str, log, allowed, site_type: str | None = None, at_window=None,
              left: list[str] = ()) -> str:
    """Shut our own hand, open the button to the person's, and listen until they close the window.

    ``at_window`` may be several steps: what the window hears is looked at between them.
    ``left``: the questions the fill left open, named in the window's line so the person sees what is theirs.
    ``allowed(url)`` says whether a document at that address may be armed (``may_release``); it is asked for
    every document, new ones too. ``at_window`` stands for the person in tests: it gets the page, and the
    call returns after it.
    """
    Controls(page).shut()
    frames = form_frames(page)
    if not frames or not all(allowed(frame.url) for frame in frames):
        log.write(state="no window")
        return NOT_SENT
    ear = Ear({urlsplit(frame.url).hostname or "" for frame in frames}, site_type)
    stands, active, warned = True, time.monotonic(), False
    context = page.context

    def told(method, url, status):
        ear.heard(method, url, status)
        if method not in ("GET", "HEAD", "OPTIONS"):
            log.write(state="answered" if status else "failed on the way", method=method,
                      host=urlsplit(url).hostname, status=status)

    def on_request(request):
        before = ear.waiting
        ear.leaves(request.method, request.url, request.is_navigation_request())
        if ear.waiting > before and not request.is_navigation_request():  # at once: no next press gets in
            _in_every_frame(page, "() => window.__hireloopPending && window.__hireloopPending()")

    def arm_all():
        for frame in page.frames:
            if urlsplit(frame.url).hostname and allowed(frame.url):
                try:
                    frame.evaluate("t => { if (window.__hireloopArm) window.__hireloopArm(t) }", token)
                except PlaywrightError:  # a frame that is gone holds no button
                    pass

    def by_hand(source, what):
        nonlocal active, warned
        active, warned = time.monotonic(), False
        if what != "key":
            ear.hand(what)

    context.expose_binding("__hireloopHand", by_hand)
    # X3: the site's own question ("Really submit?") is the person's. Playwright answers No by itself unless
    # somebody listens; we listen and answer nothing. Untried in a visible window (with H2).
    context.on("dialog", lambda dialog: log.write(state="the site asked a question"))
    context.on("request", on_request)

    def on_socket(socket):
        ear.socket_opened()
        socket.on("framesent", lambda payload: ear.socket_frame())

    page.on("websocket", on_socket)
    context.on("page", lambda opened: opened.on("websocket", on_socket))
    context.on("response", lambda response: told(response.request.method, response.request.url, response.status))
    context.on("requestfailed", lambda request: told(request.method, request.url, None))
    page.on("domcontentloaded", lambda _: arm_all())  # a next page of the form
    log.write(state="handed over")
    arm_all()
    if left:  # the page's own words, set as text, never as markup
        named = "; ".join(left[:8]) + (f"; and {len(left) - 8} more" if len(left) > 8 else "")
        line = f"Yours now: check it, then press the button yourself. Left for you: {named}"
        for frame in page.frames[:1]:
            try:
                frame.evaluate("t => window.__hireloopSay && window.__hireloopSay(t)", line)
            except PlaywrightError:
                pass
    said, heard, done = NOT_SENT, 0, False

    def look():
        nonlocal heard, done
        if done:
            return
        if ear.waiting:  # a send is out: nothing more is pressed until it is answered (H10)
            _in_every_frame(page, "() => window.__hireloopPending && window.__hireloopPending()")
            return
        done = ear.answered() and confirmed(page)  # looked at again and again: a page may say it late
        if done:
            _in_every_frame(page, "() => window.__hireloopShut && window.__hireloopShut()")
        elif len(ear.answers) != heard:  # answered, the form still there: the person may correct and press
            heard = len(ear.answers)
            page.wait_for_timeout(1500)
            if not (ear.answered() and confirmed(page)):
                arm_all()

    try:
        steps = at_window if isinstance(at_window, list) else [at_window] if at_window else []
        for number, step in enumerate(steps):
            step(page)
            for _ in range(8 if number + 1 < len(steps) else 0):
                page.wait_for_timeout(300)
                look()
        while True:
            page.wait_for_timeout(300)
            look()
            stands = done is False and bool(form_frames(page, _STILL_A_FORM))
            said = ear.state(done, stands)
            idle = time.monotonic() - active
            if at_window or idle >= WAIT_S or page.is_closed():
                break
            if idle >= WAIT_S - WARN_S and not warned:
                warned = True
                _in_every_frame(page, "() => window.__hireloopSay && window.__hireloopSay("
                                      "'This window closes in two minutes unless you press a key or click.')")
    except PlaywrightError:  # the window was closed under us: what was last seen stands
        said = ear.state(done, stands)
    log.write(state=said)
    return said
