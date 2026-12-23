"""Fill and read back each control type. This module owns every click and key press.

A locator is a mapping ``{"by": ..., "value": ..., "name": ...}`` as in systemdesign §2.
"""

import re
from pathlib import Path

from playwright.sync_api import ElementHandle, Frame, Locator, Page

SUBMIT_BARRIER = """
(() => {
  const blocked = () => { window.__hireloopBlockedSubmits = (window.__hireloopBlockedSubmits || 0) + 1; };
  window.addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation(); blocked(); }, true);
  HTMLFormElement.prototype.submit = blocked;
  HTMLFormElement.prototype.requestSubmit = blocked;
})();
"""

_SUBMITS = re.compile(r"\b(submit|send|apply)\b", re.I)
_NEXT = re.compile(r"^\s*(next|continue)\s*$", re.I)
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

_READ_COMBOBOX = """e => {
  const box = e.closest('.select__control');
  if (!box) return e.value;
  const many = [...box.querySelectorAll('.select__multi-value__label')].map(n => n.innerText.trim());
  if (many.length) return many;
  const one = box.querySelector('.select__single-value');
  return one ? one.innerText.trim() : '';
}"""


class SubmitRefused(Exception):
    """A click or key press that could submit the application."""


class ControlError(Exception):
    """A field could not be found, or no option fits."""


def _same(text: str) -> str:
    return " ".join(text.split()).casefold()


class Controls:
    """The control layer for one page."""

    def __init__(self, page: Page, submit_locators: list[dict] | None = None, timeout_ms: int = 5000):
        self.page = page
        self.submit_locators = submit_locators or []
        self.timeout_ms = timeout_ms

    # finding

    def _scope(self, frame: list[str]) -> Page | Frame:
        scope = self.page
        for css in frame:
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
        scope = self._scope(frame or [])
        for spec in locators:
            found = self._locator(scope, spec)
            if not hidden_ok:
                found = found.filter(visible=True)
            if found.count() == 1:
                return found
        raise ControlError(f"no locator matches exactly one element: {locators}")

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
        if self._is_listed_submit(element):
            raise SubmitRefused("element is the site's submit button")
        if info["buttonLike"] and any(_SUBMITS.search(name) for name in info["names"]):
            raise SubmitRefused(f"name reads as submitting: {info['names']}")
        if info["submitType"] and not any(_NEXT.match(name) for name in info["names"]):
            raise SubmitRefused(f"submit-type button that is not next/continue: {info['names']}")

    def click(self, target: Locator) -> None:
        """Click one element, unless it could submit."""
        element = target.element_handle(timeout=self.timeout_ms)
        self._guard(element)
        element.click(timeout=self.timeout_ms)

    def press(self, target: Locator, key: str) -> None:
        """Press a navigation key. Enter is allowed only inside an open dropdown list."""
        in_open_list = target.get_attribute("aria-expanded") == "true"
        if key not in _SAFE_KEYS and not (key == "Enter" and in_open_list):
            raise SubmitRefused(f"key {key!r} can submit a form")
        target.press(key, timeout=self.timeout_ms)

    def blocked_submits(self) -> int:
        """Submit events the page barrier had to cancel, over all frames."""
        return sum(f.evaluate("window.__hireloopBlockedSubmits || 0") for f in self.page.frames)

    # filling

    def set_value(self, locators: list[dict], value: str, frame: list[str] | None = None) -> None:
        """Type into a text, textarea or date field."""
        self.find(locators, frame).fill(value, timeout=self.timeout_ms)

    def select_option(self, locators: list[dict], label: str, frame: list[str] | None = None) -> None:
        """Pick from a native select."""
        self.find(locators, frame).select_option(label=label, timeout=self.timeout_ms)

    def _pick(self, box: Locator, option: str, frame: list[str] | None) -> None:
        """Click the option of box's open list: the exact label, else the only one starting with it."""
        scope = self._scope(frame or [])
        listbox = box.get_attribute("aria-controls") or box.get_attribute("aria-owns")
        options = (scope.locator(f'[id="{listbox}"]') if listbox else scope).get_by_role("option")
        wanted = _same(option)
        for _ in range(int(self.timeout_ms / 100)):
            labels = [_same(t) for t in options.all_inner_texts()]
            exact = [i for i, t in enumerate(labels) if t == wanted]
            starts = [i for i, t in enumerate(labels) if t.startswith(wanted)]
            hits = exact or starts
            if len(hits) == 1:
                self.click(options.nth(hits[0]))
                return
            self.page.wait_for_timeout(100)
        raise ControlError(f"no single option for {option!r}; offered: {options.all_inner_texts()[:15]}")

    def open_then_pick(self, locators: list[dict], option: str, frame: list[str] | None = None) -> None:
        """Open a custom dropdown and click an option."""
        box = self.find(locators, frame)
        self.click(box)
        if box.get_attribute("aria-expanded") != "true":
            self.press(box, "ArrowDown")
        self._pick(box, option, frame)

    def type_then_pick(self, locators: list[dict], option: str, frame: list[str] | None = None,
                       query: str | None = None) -> None:
        """Type into a filtering dropdown or typeahead, then click the option."""
        box = self.find(locators, frame)
        self.click(box)
        text = (query or option).replace("\r", " ").replace("\n", " ")
        box.press_sequentially(text, delay=20, timeout=self.timeout_ms)
        self._pick(box, option, frame)

    def pick_phone_country(self, country: str, frame: list[str] | None = None) -> None:
        """Set the country of an intl-tel-input phone field."""
        scope = self._scope(frame or [])
        button = scope.locator(".iti__selected-country")
        self.click(button)
        search = scope.locator(".iti__search-input")
        search.fill(country, timeout=self.timeout_ms)
        options = scope.locator(".iti__country-list [role=option]").filter(visible=True)
        match = options.filter(has=scope.locator(".iti__country-name", has_text=re.compile(f"^{re.escape(country)}$")))
        self.click(match)

    def check(self, locators: list[dict], frame: list[str] | None = None) -> None:
        """Tick a radio button or checkbox."""
        box = self.find(locators, frame)
        self._guard(box.element_handle(timeout=self.timeout_ms))
        box.check(timeout=self.timeout_ms)

    def set_file(self, locators: list[dict], path: Path, frame: list[str] | None = None) -> None:
        """Upload a file. File inputs are often visually hidden."""
        self.find(locators, frame, hidden_ok=True).set_input_files(path, timeout=self.timeout_ms)

    # reading back

    def read(self, control: str, locators: list[dict], frame: list[str] | None = None):
        """Return what the page now holds for a field."""
        if control == "file":
            return self.find(locators, frame, hidden_ok=True).evaluate("e => [...e.files].map(f => f.name)")
        field = self.find(locators, frame)
        if control in ("radio", "checkbox"):
            return field.is_checked()
        if control in ("combobox", "multiselect", "typeahead"):
            return field.evaluate(_READ_COMBOBOX)
        if control == "select":
            return field.evaluate("e => e.selectedOptions[0] ? e.selectedOptions[0].label : ''")
        return field.input_value()
