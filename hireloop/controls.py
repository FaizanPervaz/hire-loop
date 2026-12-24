"""Fill and read back each control type. This module owns every click and key press.

A locator is a mapping ``{"by": ..., "value": ..., "name": ...}`` as in systemdesign §2.
"""

import functools
import re
from pathlib import Path

from playwright.sync_api import ElementHandle, Frame, Locator, Page

from hireloop.restricted import UNKNOWN
from hireloop.places import fitting, is_address, queries, same_address, same_place

_CAPTCHA = ('iframe[src*="recaptcha"][src*="bframe"], iframe[src*="hcaptcha"][src*="challenge"], '
            'iframe[src*="captcha-delivery.com/captcha"]')

_SUBMITS = re.compile(r"submit|finish|complete|confirm|\bsend\b|\bapply\b|\bhand in\b", re.I)
_NEXT = re.compile(r"^\s*(next|next step|continue|save and continue|save & continue|proceed)[\s>\u203a\u2192\u00bb]*$", re.I)
_SAFE_KEYS = {"Tab", "Escape", "ArrowDown", "ArrowUp"}

_DESCRIBE = """el => {
  const e = el.closest('button,input,a,[role=button]') || (el.closest('label') || {}).control || el;
  const tag = e.tagName.toLowerCase();
  const type = (e.getAttribute('type') || '').toLowerCase();
  const labelled = (e.getAttribute('aria-labelledby') || '').split(' ')
      .map(id => (document.getElementById(id) || {}).innerText || '').join(' ');
  const buttonLike = tag === 'button' || tag === 'a' || e.getAttribute('role') === 'button'
      || (tag === 'input' && ['submit', 'image', 'button'].includes(type));
  const submitType = !!e.form && ((tag === 'button' && type !== 'button' && type !== 'reset')
      || (tag === 'input' && (type === 'submit' || type === 'image')));
  const names = [e.getAttribute('aria-label'), labelled, e.innerText,
      buttonLike ? e.value : '', e.getAttribute('title'), e.getAttribute('alt')];
  return {buttonLike, submitType, names: names.map(n => (n || '').trim()).filter(Boolean)};
}"""

_HELD = r"""e => {
  if (e.type === 'checkbox' || e.type === 'radio') return e.checked ? 'ticked' : '';
  if (e.tagName === 'SELECT') {
    const o = e.selectedOptions[0];
    return !o || !o.value || /^\s*(-+|—+|select\b|choose\b|please\b)/i.test(o.label) ? '' : o.label.trim();
  }
  return ['file', 'submit', 'button', 'hidden'].includes(e.type) ? '' : (e.value || '').trim();
}"""

# Emptied the way the page notices: with the events a person's own change would send.
_EMPTY = r"""e => {
  if (e.tagName === 'SELECT') {
    const blank = [...e.options].findIndex(o => !o.value || /^\s*(-+|—+|select\b|choose\b|please\b)/i.test(o.label));
    e.selectedIndex = blank;  // -1 shows nothing when the list has no blank
  } else {
    const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set;
    set.call(e, '');
  }
  e.dispatchEvent(new Event('input', {bubbles: true}));
  e.dispatchEvent(new Event('change', {bubbles: true}));
}"""

_READ_COMBOBOX = """e => {
  const box = e.closest('.select__control');
  if (!box && 'hireloopBlank' in e.dataset) {  // a button that opens a list: what it says now, unless unchanged
    // The lines it showed empty ("Select an option") stay beside a choice on some pages: they are not part of it.
    const lines = text => text.split('\\n').map(l => l.trim()).filter(Boolean);
    const blank = new Set(lines(e.dataset.hireloopBlank));
    return lines(e.innerText).filter(l => !blank.has(l)).join(' ');
  }
  if (!box) return e.value;
  const many = [...box.querySelectorAll('.select__multi-value__label')].map(n => n.innerText.trim());
  if (many.length) return many;
  const one = box.querySelector('.select__single-value');
  return one ? one.innerText.trim() : '';
}"""


# One of two buttons reading Yes and No, never one that could submit.
_IS_CHOICE_BUTTON = """e => e.tagName === 'BUTTON' && e.type === 'button' && /^\\s*(yes|no)\\s*$/i.test(e.textContent)"""
_PRESSED = """e => e.getAttribute('aria-pressed') === 'true' || e.getAttribute('aria-checked') === 'true'
  || /(^|[\\s_-])(active|selected|checked)/i.test(e.className)"""


# The whole name of a control that may open an application form. "Apply" otherwise reads as sending.
OPENS_FORM = re.compile(r"\s*(?:application|apply|apply now|apply for this job)\s*", re.I)
# What only an application form has: none of these on the page means there is nothing yet to send.
_HAS_FORM = 'input[type=email], input[type=file], textarea'

# What is on the page before a box is typed into, and which visible texts appeared since.
_REMEMBER = """box => { window.__hireloopBefore = new WeakSet(
  [...box.ownerDocument.querySelectorAll('body *')].filter(e => e.checkVisibility())); }"""
_MARK_NEW = """box => {
  const before = window.__hireloopBefore;
  const all = [...box.ownerDocument.querySelectorAll('body *')];
  all.forEach(e => e.removeAttribute('data-hireloop-offered'));
  if (!before) return 0;
  const own = e => !before.has(e) && e.checkVisibility() && (e.innerText || '').trim();
  const fresh = all.filter(e => own(e) && ![...e.children].some(own));
  fresh.forEach(e => e.setAttribute('data-hireloop-offered', ''));
  return fresh.length;
}"""


_MENU_ITEMS = "[role^=menuitem]:visible, [role=treeitem]:visible"

# Words that say the button may be the end, not another page.
_SENDING_WORDS = re.compile(r"\b(?:review|submit\w*|apply|send\w*|finish\w*)\b|complete your application", re.I)

# The smallest block that holds the button and no field, and what the button is described by.
_BESIDE = """e => {
  let block = e;
  while (block.parentElement && block.parentElement !== document.body
         && !block.parentElement.querySelector('input:not([type=hidden]), textarea, select')) block = block.parentElement;
  const described = (e.getAttribute('aria-describedby') || '').split(' ')
      .map(id => (document.getElementById(id) || {}).textContent || '').join(' ');
  return (block.innerText || block.textContent || '') + ' ' + described;
}"""

# Whether the page says that another page follows.
_ANNOUNCES_MORE = r"""() => {
  const more = (a, b) => Number(a) < Number(b);
  const said = [...document.body.innerText.matchAll(/\b(?:step|page)\s+(\d+)\s*(?:of|\/)\s*(\d+)\b/gi)];
  if (said.length) return said.some(m => more(m[1], m[2]));
  for (const e of document.querySelectorAll('p, span, div, li, h1, h2, h3')) {
    const m = (e.textContent || '').trim().match(/^(\d+)\s*\/\s*(\d+)$/);
    if (m && e.checkVisibility() && more(m[1], m[2])) return true;
  }
  const current = document.querySelector('[aria-current=step]');
  if (current && current.nextElementSibling) return true;
  return [...document.querySelectorAll('[role=progressbar][aria-valuenow][aria-valuemax]')]
      .some(e => /step|page/i.test(e.getAttribute('aria-label') || '') && more(e.getAttribute('aria-valuenow'), e.getAttribute('aria-valuemax')));
}"""


def is_next(name: str) -> bool:
    """Whether a button's whole name reads as going to the next page."""
    return bool(_NEXT.match(name))


# Only a hand makes a trusted event; a site's script cannot. The note holds which box, never what is in it.
# A click into a text box is not a choice, so clicks count only on things that are chosen by clicking.
_WATCH = """e => {
  e.__hireloopSeen = true;  // gone when the page replaces the box
  // Leave the box the agent typed in last: else its "change" comes when the person clicks elsewhere, as theirs.
  e.ownerDocument.activeElement?.blur?.();
  // A new window starts a clean note: what was typed since the last one was the agent's own.
  if (window.__hireloop) { window.__hireloop.seen.clear(); window.__hireloop.acted = false; return; }
  const w = window.__hireloop = {seen: new Set(), acted: false};
  const note = t => { if (t) { w.seen.add(t); if (t.id) w.seen.add(t.id); } };
  for (const type of ['input', 'change'])
    window.addEventListener(type, v => { if (v.isTrusted) note(v.composedPath()[0]); }, true);
  window.addEventListener('keydown', v => { if (v.isTrusted) w.acted = true; }, true);
  window.addEventListener('click', v => {
    if (!v.isTrusted) return;
    w.acted = true;
    note(v.composedPath()[0].closest?.('button, [role=button], [role=radio], [role=checkbox], '
      + 'input[type=radio], input[type=checkbox]'));
  }, true);
}"""


class SubmitRefused(Exception):
    """A click or key press that could submit the application."""


class ControlError(Exception):
    """A field could not be found, or no option fits."""


def _same(text: str) -> str:
    return " ".join(text.split()).casefold()


def _changes(method):
    """A method that can change a page. It refuses once the page was handed to the person."""
    @functools.wraps(method)
    def held_back(self, *args, **kwargs):
        if getattr(self.page.context, "hireloop_shut", False) is True:
            raise SubmitRefused("the page is the person's now")
        return method(self, *args, **kwargs)

    held_back.changes_the_page = True
    return held_back


class Controls:
    """The control layer for one page."""

    def __init__(self, page: Page, submit_locators: list[dict] | None = None, timeout_ms: int = 5000):
        self.page = page
        self.submit_locators = submit_locators or []
        self.timeout_ms = timeout_ms
        self._sealed = False

    def shut(self) -> None:
        """The door (ini-51r.42 H11): from here nothing of ours changes anything on any page of this browser."""
        self.page.context.hireloop_shut = True

    # finding

    def scope(self, frame: list[str] | None) -> Page | Frame:
        """The page, or the frame at this iframe path."""
        scope = self.page
        for css in frame or []:
            handle = scope.wait_for_selector(css, timeout=self.timeout_ms)
            scope = handle.content_frame() if handle else None
            if scope is None:
                raise ControlError(f"no frame at {css}")
        return scope

    def _locator(self, scope: Page | Frame, spec: dict) -> Locator:
        by, value = spec["by"], spec["value"]
        if by == "id":
            return scope.locator(f'[id="{value}"]')
        if by == "name":
            return scope.locator(f'[name="{value}"]')
        if by == "test_id":
            return scope.locator(f'[data-testid="{value}"], [data-automation-id="{value}"]')
        if by == "label":
            return scope.get_by_label(value, exact=True)
        if by == "role":
            return scope.get_by_role(value, name=spec.get("name"), exact=True)
        if by == "css":
            return scope.locator(value)
        raise ControlError(f"unknown locator kind {by!r}")

    def find(self, locators: list[dict], frame: list[str] | None = None, hidden_ok: bool = False) -> Locator:
        """Return the first locator, in order, that matches exactly one (visible) element."""
        scope = self.scope(frame or [])
        for spec in locators:
            found = self._locator(scope, spec)
            if not hidden_ok:
                found = found.filter(visible=True)
            if found.count() == 1:
                return found
        raise ControlError(f"no locator matches exactly one element: {locators}")

    def find_final(self, locators: list[dict], frame: list[str] | None = None) -> Locator:
        """The final button: the one match, or of several the only one whose name reads as sending."""
        try:
            return self.find(locators, frame)
        except ControlError:
            scope = self.scope(frame)
            for spec in locators:
                matches = self._locator(scope, spec).filter(visible=True).all()
                sending = [m for m in matches if any(_SUBMITS.search(n) for n in m.evaluate(_DESCRIBE)["names"])]
                if len(sending) == 1:
                    return sending[0]
            raise

    # the guard

    def _is_listed_submit(self, element: ElementHandle) -> bool:
        frame = element.owner_frame()
        for spec in self.submit_locators:
            for other in self._locator(frame, spec).element_handles():
                if element.evaluate("(e, s) => s === e || s.contains(e) || e.contains(s)", other):
                    return True
        return False

    def _guard(self, element: ElementHandle) -> None:
        info = element.evaluate(_DESCRIBE)
        # The generic "any submit button" list also matches a Next button: a plain Next is not the end.
        if self._is_listed_submit(element) and not any(_NEXT.match(name) for name in info["names"]):
            raise SubmitRefused("element is the site's submit button")
        if info["buttonLike"] and any(_SUBMITS.search(name) for name in info["names"]):
            raise SubmitRefused(f"name reads as submitting: {info['names']}")
        if info["submitType"] and not any(_NEXT.match(name) for name in info["names"]):
            raise SubmitRefused(f"submit-type button that is not next/continue: {info['names']}")

    def announces_more(self, frame: list[str] | None = None) -> bool:
        """Whether the page says that another page follows this one."""
        return bool(self.scope(frame).evaluate(_ANNOUNCES_MORE))

    def _guard_next(self, element: ElementHandle) -> None:
        """A Next that may be the end is not pressed: unclear means stop and show the page."""
        if _SENDING_WORDS.search(element.evaluate(_BESIDE)):
            raise SubmitRefused("words of sending stand beside the button")
        frame = element.owner_frame()
        if frame.evaluate(_ANNOUNCES_MORE):
            return
        for other in frame.query_selector_all("button, input[type=submit], input[type=button], [role=button]"):
            if other.is_visible() and any(_SUBMITS.search(n) for n in other.evaluate(_DESCRIBE)["names"]):
                return  # the final button is here too, so this one is not it
        raise SubmitRefused("no further page is announced and no final button shows")

    @_changes
    def click(self, target: Locator) -> None:
        """Click one element, unless it could submit."""
        element = target.element_handle(timeout=self.timeout_ms)
        self._guard(element)
        onward = element.evaluate(
            "(e) => e.hasAttribute('data-hireloop-next')") or any(is_next(n) for n in element.evaluate(_DESCRIBE)["names"])
        if not onward:
            element.click(timeout=self.timeout_ms)
            return
        self._guard_next(element)
        frame = element.owner_frame()
        frame.evaluate("window.__hireloopGo = true")  # only the agent's own click may post a page
        try:
            element.click(timeout=self.timeout_ms)
        finally:
            try:
                frame.evaluate("window.__hireloopGo = false")
            except Exception:  # the page has moved on, and the flag with it
                pass

    @_changes
    def press(self, target: Locator, key: str) -> None:
        """Press a navigation key. Enter is allowed only inside an open dropdown list."""
        in_open_list = target.get_attribute("aria-expanded") == "true"
        if key not in _SAFE_KEYS and not (key == "Enter" and in_open_list):
            raise SubmitRefused(f"key {key!r} can submit a form")
        target.press(key, timeout=self.timeout_ms)

    def blocked_submits(self) -> int:
        """Submit events the page barrier had to cancel, over all frames, less the pages' own widgets."""
        # Both numbers live in the frame: a frame that loads something else starts both again.
        return sum(f.evaluate("(window.__hireloopBlockedSubmits || 0) - (window.__hireloopApart || 0)")
                   for f in self.page.frames)

    @_changes
    def set_plumbing_apart(self) -> list[str]:
        """Call before anything is filled or clicked: what a script has sent from a form with no field
        by then was the page's own widget, not the application. It stayed cancelled; it is not counted.
        Clicks, keys, submit events and anything later are never set apart.
        """
        apart = """() => {
          const bare = (window.__hireloopBlockedWhat || []).filter(w => w.includes(' of a form with no field'));
          window.__hireloopApart = bare.length;
          return bare;
        }"""
        return [what.strip() for f in self.page.frames for what in f.evaluate(apart)]

    def blocked_what(self) -> list[str]:
        """How and on which element each cancelled submit was tried, over all frames."""
        return [what for f in self.page.frames for what in f.evaluate("window.__hireloopBlockedWhat || []")]

    def captcha_shown(self) -> bool:
        """True when a CAPTCHA challenge is visible. The invisible reCAPTCHA badge is not one."""
        return any(f.locator(_CAPTCHA).filter(visible=True).count() for f in self.page.frames)

    def next_button(self, frame: list[str] | None = None, known: str | None = None) -> Locator | None:
        """The control that goes to the next page: a plain Next or Continue, or the name that worked before."""
        buttons = self.scope(frame).locator("button, input[type=submit], input[type=button], [role=button]")
        for button in buttons.filter(visible=True).all()[:100]:
            name = " ".join((button.get_attribute("aria-label") or button.inner_text()
                             or button.get_attribute("value") or "").split())
            if _NEXT.match(name) or (known and name == known):
                button.evaluate("e => e.setAttribute('data-hireloop-next', '')")  # held to the Next rule
                return button
        return None

    def has_form(self) -> bool:
        """Whether application fields show, in the page or a visible frame."""
        return self.form_shows() is True

    def form_shows(self):
        """True or False; UNKNOWN when nothing shows but a frame that is still there could not be read."""
        unread = False
        for frame in self.page.frames:
            try:
                if frame.parent_frame and not frame.frame_element().is_visible():
                    continue
                # A frame that loads only when scrolled to has not begun: it holds no form, and asking it hangs.
                if frame.parent_frame and frame.url in ("", "about:blank") \
                        and frame.frame_element().get_attribute("loading") == "lazy":
                    continue
                found = frame.locator(_HAS_FORM)
                if any(box.is_visible() or box.get_attribute("type") == "file" and box.evaluate(
                        "e => e.parentElement.checkVisibility()") for box in found.all()):
                    return True
            except Exception:
                if self.page.is_closed():
                    raise
                unread = unread or not frame.is_detached()  # a frame that went away says nothing more
        return UNKNOWN if unread else False

    def _openers(self) -> list[tuple[str, ElementHandle]]:
        """Visible controls that may be clicked to reach a form: in no form, submitting nothing."""
        found = []
        candidates = self.page.locator("[role=tab], button, a, [role=button]").filter(visible=True)
        for element in candidates.all()[:200]:
            try:
                handle = element.element_handle(timeout=self.timeout_ms)
                name = " ".join((element.get_attribute("aria-label") or element.inner_text()).split())
                if not name or len(name) > 60 or handle.evaluate("e => !!(e.form || e.closest('form'))") \
                        or self._is_listed_submit(handle):
                    continue
                if not OPENS_FORM.fullmatch(name):  # anything else must pass the Submit guard
                    self._guard(handle)
            except Exception:  # refused, or gone
                continue
            found.append((name, handle))
        return found

    def offers(self, name: str) -> bool:
        """Whether a control of this name is there to be pressed."""
        try:
            return any(found == name for found, _ in self._openers())
        except Exception:  # the page is still changing
            return False

    @_changes
    def open_form(self, known: str | None = None, choose=None) -> str | None:
        """Click one control that leads to the application, when no form shows yet. Returns its name.

        Tried in order: the name that worked before on this kind of site, a plain Apply or Application
        (the one naming the Submit guard's rule does not cover, hence the narrow conditions), then the
        one ``choose(names)`` picks.
        """
        if self.has_form():
            return None
        openers = self._openers()
        names = [name for name, _ in openers]
        plain = sorted((i for i, name in enumerate(names) if OPENS_FORM.fullmatch(name)),
                       key=lambda i: names[i].casefold() != "application")  # a tab before a button
        pick = names.index(known) if known in names else plain[0] if plain else None
        if pick is None and choose and names:
            pick = choose(names[:40])
        if pick is None or not 0 <= pick < len(openers):
            return None
        openers[pick][1].click(timeout=self.timeout_ms)
        return names[pick]

    # filling

    def _seal(self) -> None:
        """From the first thing put into a form on, no button called Apply is let through, on any page."""
        if self._sealed:
            return
        self._sealed = True
        script = "window.__hireloopSeal && window.__hireloopSeal()"
        self.page.context.add_init_script(script)  # later documents, after the barrier's own script
        for frame in self.page.frames:
            try:
                frame.evaluate(script)
            except Exception:  # a frame that is gone holds no button
                pass

    @_changes
    def set_value(self, locators: list[dict], value: str, frame: list[str] | None = None) -> None:
        """Type into a text, textarea or date field."""
        self._seal()
        self.find(locators, frame).fill(value, timeout=self.timeout_ms)

    @_changes
    def select_option(self, locators: list[dict], label: str, frame: list[str] | None = None) -> None:
        """Pick from a native select."""
        self._seal()
        self.find(locators, frame).select_option(label=label, timeout=self.timeout_ms)

    @_changes
    def _pick(self, box: Locator, option: str, frame: list[str] | None, place: bool = False) -> str:
        """Click the option of box's open list whose label is exactly option, and return that label.

        Labels are compared ignoring case and spacing. For a place only, the single label that adds
        ", region" parts to option also counts.
        """
        scope = self.scope(frame or [])
        wanted = _same(option)
        for _ in range(int(self.timeout_ms / 100)):
            options = self._offered(box, scope)
            labels = [_same(t) for t in options.all_inner_texts()]
            exact = [i for i, t in enumerate(labels) if t == wanted]
            # A city alone is never enough: "Lahore" is not proof of "Lahore, Virginia".
            longer = [i for i, t in enumerate(labels) if place and "," in wanted and t.startswith(wanted + ",")]
            elsewhere = [] if not place or exact or longer else [
                i for i, text in enumerate(options.all_inner_texts())
                if (same_address if is_address(option) else same_place)(text.strip(), option)]
            if place and not (exact or longer or elsewhere) and not is_address(option):
                elsewhere = fitting([text.strip() for text in options.all_inner_texts()], option)
            hits = exact or longer or elsewhere
            if len(hits) == 1:
                chosen = options.nth(hits[0])
                label = chosen.inner_text().strip()
                self.click(chosen)
                return label
            self.page.wait_for_timeout(100)
        raise ControlError(f"no single option for {option!r}; offered: {options.all_inner_texts()[:15]}")

    def _offered(self, box: Locator, scope: Page | Frame) -> Locator:
        """The choices a box offers now: its own list; else what typing created; else any option.

        Many pickers give their suggestions no role. What was not on the page before the typing
        began is the one thing they share.
        """
        listbox = box.get_attribute("aria-controls") or box.get_attribute("aria-owns")
        if listbox:  # a list, or a menu: its choices go by several names
            within = scope.locator(f'[id="{listbox}"]')
            return within.get_by_role("option").or_(within.locator(_MENU_ITEMS))
        if box.evaluate(_MARK_NEW):
            return scope.locator("[data-hireloop-offered]")
        return scope.get_by_role("option")

    @staticmethod
    def _choices(where) -> Locator:
        """The choices of an open list: options, or the menu items some widgets use instead."""
        return where.get_by_role("option").or_(where.get_by_role("menuitemradio"))

    @_changes
    def list_options(self, locators: list[dict], frame: list[str] | None = None) -> list[str]:
        """Open a custom dropdown, read its option labels and close it. Empty when options come from typing."""
        box = self.find(locators, frame)
        button = box.evaluate("e => e.tagName !== 'INPUT'")
        box.evaluate(_REMEMBER)
        self.click(box)
        if box.get_attribute("aria-expanded") != "true":
            self.press(box, "ArrowDown")
        labels: list[str] = []
        for tick in range(int(max(self.timeout_ms, 4000) / 100)):  # a slow list is waited for, not read as empty
            self.page.wait_for_timeout(100)
            listbox = box.get_attribute("aria-controls") or box.get_attribute("aria-owns")
            if listbox or button:  # a named list, or for a button whatever opened
                labels = self._offered(box, self.scope(frame)).all_inner_texts()
            if labels:
                break
            if tick == 10 and box.get_attribute("aria-expanded") != "true":
                self.press(box, "ArrowDown")
        self.press(box, "Escape")
        # Not every list closes on Escape, and a list left open is closed by the next click: close it now.
        if button and labels and self._offered(box, self.scope(frame)).filter(visible=True).count():
            self.click(box)
        return [label.strip() for label in labels]

    @_changes
    def open_then_pick(self, locators: list[dict], option: str, frame: list[str] | None = None) -> str:
        """Open a custom dropdown and click an option."""
        self._seal()
        box = self.find(locators, frame)
        box.evaluate(_REMEMBER)
        self.click(box)
        if box.get_attribute("aria-expanded") != "true":
            self.press(box, "ArrowDown")
        return self._pick(box, option, frame)

    @_changes
    def type_then_pick(self, locators: list[dict], option: str, frame: list[str] | None = None,
                       query: str | None = None, place: bool = False) -> str:
        """Type into a filtering dropdown or typeahead, then click the option."""
        self._seal()
        box = self.find(locators, frame)
        self.click(box)
        if place and box.evaluate("e => !!e.value"):  # words already there would be typed onto
            box.fill("", timeout=self.timeout_ms)
        box.evaluate(_REMEMBER)
        text = (query or option).replace("\r", " ").replace("\n", " ")
        box.press_sequentially(text, delay=20, timeout=self.timeout_ms)
        label = self._pick(box, option, frame, place)
        if place:
            self._wait_for_value(box, label, text)
        return label

    def _wait_for_value(self, box: Locator, label: str, typed: str) -> None:
        """Some place lists write the chosen value only after looking it up: read back too soon, it is the typed text."""
        for _ in range(int(self.timeout_ms / 100)):
            try:
                held = box.input_value(timeout=self.timeout_ms)
                if _same(held) == _same(label) or held != typed and (same_place(held, label) or same_address(held, label)):
                    return
            except Exception:  # not an input, or redrawn: the read-back judges it
                return
            self.page.wait_for_timeout(100)

    @_changes
    def type_then_pick_place(self, locators: list[dict], place: str, frame: list[str] | None = None) -> str:
        """Pick this place from a search box, typing more of it if the first words offer only other places."""
        attempts = queries(place)
        for number, query in enumerate(attempts, 1):
            try:
                return self.type_then_pick(locators, place, frame, query=query, place=True)
            except ControlError:
                self.find(locators, frame).fill("")
                if number == len(attempts):
                    raise

    @_changes
    def search_options(self, locators: list[dict], typed: str, frame: list[str] | None = None) -> list[str]:
        """Type into a search box, read the offered matches once they hold still, and clear the box."""
        self._seal()
        box = self.find(locators, frame)
        self.click(box)
        box.fill("", timeout=self.timeout_ms)
        box.press_sequentially(typed.replace("\r", " ").replace("\n", " "), delay=20, timeout=self.timeout_ms)
        self.page.wait_for_timeout(1500)  # a slow list still shows the last search before this
        listbox = box.get_attribute("aria-controls") or box.get_attribute("aria-owns")
        scope = self.scope(frame or [])
        options = self._choices(scope.locator(f'[id="{listbox}"]') if listbox else scope)
        labels: list[str] = []
        for _ in range(int(self.timeout_ms / 500)):
            seen, labels = labels, [label.strip() for label in options.all_inner_texts()]
            if labels and labels == seen:
                break
            self.page.wait_for_timeout(500)
        self.press(box, "Escape")
        box.fill("", timeout=self.timeout_ms)
        return labels

    @_changes
    def watch(self, locators: list[dict], frame: list[str] | None = None) -> None:
        """Note from now on which boxes of this box's document a hand types in, chooses or clicks."""
        self.find(locators, frame, hidden_ok=True).evaluate(_WATCH)

    def touched(self, locators: list[dict], frame: list[str] | None = None) -> tuple[bool, bool, bool]:
        """(a hand touched this box since ``watch``, a hand did anything at all, the note cannot be trusted:
        the box was replaced or its document was never watched)."""
        return tuple(self.find(locators, frame, hidden_ok=True).evaluate(
            "e => { const w = window.__hireloop; if (!w) return [false, false, true];"
            " return [w.seen.has(e) || !!e.id && w.seen.has(e.id), w.acted, !e.__hireloopSeen]; }"))

    def held(self, control: str, locators: list[dict], frame: list[str] | None = None) -> str:
        """What stands in a box now, in words; "" for nothing or a placeholder."""
        if control in ("combobox", "multiselect"):
            shown = self.read(control, locators, frame)
            return ", ".join(shown) if isinstance(shown, list) else str(shown or "")
        return self.find(locators, frame, hidden_ok=control == "checkbox").evaluate(_HELD)

    def locked(self, control: str, locators: list[dict], frame: list[str] | None = None) -> bool:
        """Whether a person could not change this box: it is the site's, never emptied and never filled."""
        try:
            box = self.find(locators, frame, hidden_ok=control in ("radio", "checkbox"))
            typed = control in ("text", "textarea", "date")  # a list box may be read-only and still pick by click
            return box.evaluate("""(e, typed) => e.matches(':disabled') || e.getAttribute('aria-disabled') === 'true'
                || typed && (e.readOnly === true || e.getAttribute('aria-readonly') === 'true')""", typed)
        except Exception:
            return False

    @_changes
    def empty(self, control: str, locators: list[dict], frame: list[str] | None = None) -> bool:
        """Take out what stands in a box; True when nothing is left in it."""
        self._seal()
        try:
            box = self.find(locators, frame, hidden_ok=control == "checkbox")
            if control == "checkbox":  # a click is what a page listens to; setting .checked is not heard
                if self.read(control, locators, frame):
                    self._guard(box.element_handle(timeout=self.timeout_ms))
                    box.evaluate("e => e.click()")
                return not self.read(control, locators, frame)
            if control in ("combobox", "multiselect"):
                clear = box.locator("xpath=ancestor::*[contains(@class,'select__control')][1]").locator(
                    ".select__clear-indicator, .select__multi-value__remove")
                for _ in range(clear.count()):
                    clear.first.click(timeout=self.timeout_ms)
            else:
                box.evaluate(_EMPTY)
            return self.held(control, locators, frame) == ""
        except Exception:
            return False

    @_changes
    def check(self, locators: list[dict], frame: list[str] | None = None) -> None:
        """Tick a radio button or checkbox."""
        self._seal()
        box = self.find(locators, frame, hidden_ok=True)
        drawn = box.locator("xpath=ancestor::*[@role='checkbox' or @role='radio'][1]")
        # Hidden counts as a person sees it: an input of no size or no opacity is not on the screen either.
        unseen = "e => !e.checkVisibility({opacityProperty: true}) || e.getBoundingClientRect().width <= 1"
        if drawn.count() == 1 and drawn.is_visible() and (not box.is_visible() or box.evaluate(unseen)):
            if not box.is_checked():
                self._guard(drawn.element_handle(timeout=self.timeout_ms))
                drawn.click(timeout=self.timeout_ms)
            return
        self._guard(box.element_handle(timeout=self.timeout_ms))
        if box.evaluate(_IS_CHOICE_BUTTON):  # a Yes/No pair made of buttons
            box.click(timeout=self.timeout_ms)
            return
        box.check(timeout=self.timeout_ms)

    def file_box(self, locators: list[dict], frame: list[str] | None = None) -> Locator:
        """The file input these locators lead to. Once a page redraws its box, one of them may lead to
        something else, a button or a name: that is not the box."""
        for at in locators:
            try:
                box = self.find([at], frame, hidden_ok=True)
            except ControlError:
                continue
            if box.evaluate("e => e.type === 'file'"):
                return box
        raise ControlError("no file box here")

    @_changes
    def set_file(self, locators: list[dict], path: Path, frame: list[str] | None = None) -> None:
        """Upload a file. File inputs are often visually hidden."""
        self._seal()
        self.file_box(locators, frame).set_input_files(path, timeout=self.timeout_ms)

    # reading back

    def read(self, control: str, locators: list[dict], frame: list[str] | None = None):
        """Return what the page now holds for a field."""
        if control == "file":
            return self.file_box(locators, frame).evaluate("e => [...e.files].map(f => f.name)")
        field = self.find(locators, frame, hidden_ok=control in ("radio", "checkbox"))  # drawn over, often
        if control in ("radio", "checkbox"):
            if field.evaluate(_IS_CHOICE_BUTTON):
                return field.evaluate(_PRESSED)
            return field.is_checked()
        if control in ("combobox", "multiselect", "typeahead"):
            return field.evaluate(_READ_COMBOBOX)
        if control == "select":
            return field.evaluate("e => e.selectedOptions[0] ? e.selectedOptions[0].label : ''")
        # An editable box has no value: what it holds is its text.
        return field.evaluate("e => 'value' in e ? e.value : e.innerText.trim()")
