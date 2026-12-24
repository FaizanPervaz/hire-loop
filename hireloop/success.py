"""success.evaluate(): the one definition of success for both agents (spec §5)."""

import re
from typing import Iterable

from hireloop.text import normalise

_EMPTY_REQUIRED = """() => {
  const seen = new Set(), empty = [];
  // A widget keeps the picked value in a hidden input; typed text beside it is no answer.
  for (const e of document.querySelectorAll('input[type=hidden][required]'))
    if (!e.value.trim() && e.parentElement.checkVisibility()) empty.push(e.name || 'hidden');
  for (const e of document.querySelectorAll('input:not([type=hidden]), textarea, select, fieldset')) {
    const group = e.closest('fieldset');
    const required = e.required || e.getAttribute('aria-required') === 'true'
        || (group && group.getAttribute('aria-required') === 'true');
    if (!required || e.getAttribute('aria-hidden') === 'true') continue;
    const many = group && group.querySelector('input[type=checkbox], input[type=radio]') ? group : null;
    const key = many || e;
    if (seen.has(key)) continue;
    seen.add(key);
    const box = e.closest('.select__control');
    const shown = many || box || (e.type === 'file' ? e.parentElement : e);
    if (!shown.checkVisibility()) continue;
    const filled = e.type === 'radio' && e.name && !many
        ? [...document.getElementsByName(e.name)].some(r => r.checked) : many ? !!many.querySelector('input:checked')
        : box ? !!box.querySelector('.select__single-value, .select__multi-value__label')
        : e.type === 'checkbox' || e.type === 'radio' ? e.checked
        : e.type === 'file' ? e.files.length > 0 : (e.value || '').trim() !== '';
    if (!filled) empty.push(e.id || e.name || e.tagName);
  }
  return empty;
}"""

# What a person sees as required: a label or legend with a star or the word, on the page and shown.
# Read as the reader reads a label: without the fallback text of its icons, or what stands in a control inside it.
_MARKED = r"""() => [...document.querySelectorAll('label, legend')].filter(e => e.checkVisibility())
  .map(e => { const copy = e.cloneNode(true); copy.querySelectorAll('svg, textarea, select, [contenteditable]').forEach(s => s.remove());
              const alone = [...copy.querySelectorAll('*')].some(n => !n.children.length && /^\s*required\s*$/i.test(n.textContent));
              const option = (e.control && /radio|checkbox/.test(e.control.type)) || !!e.querySelector('input[type=radio],input[type=checkbox]');
              return {text: copy.textContent.replace(/\s+/g, ' ').trim(), alone, option}; })
  // The word counts on its own or in brackets beside a label, never inside an option or a sentence.
  .filter(t => t.alone || (!t.option && /\brequired\s*[:.]?\s*$/i.test(t.text) && t.text.split(' ').length <= 5) || /(^\s*[*✱∗＊])|([*✱∗＊]\s*(required)?|\(required\)|\[required\])\s*[:.]?\s*$/i.test(t.text))
  .map(t => t.text)"""

_BUTTONS = """() => [...document.querySelectorAll('button, input[type=submit], input[type=button], [role=button]')]
  .filter(e => e.checkVisibility() && !e.disabled)
  .map(e => (e.getAttribute('aria-label') || e.value || e.textContent || '').replace(/\\s+/g, ' ').trim())"""

# "Continue with LinkedIn" is a sign-in, not a next page.
_NEXT = re.compile(r"(?:save (?:and|&) )?(?:next|continue|proceed)(?: (?:step|page|to \w[\w ]*))?[ >›→»]*", re.I)

_VISIBLE_ERRORS = """() => [...document.querySelectorAll('[aria-invalid=true], [id$=-error], [role=alert]')]
  .filter(e => e.checkVisibility() && (e.getAttribute('aria-invalid') === 'true' || e.textContent.trim()))
  .length"""


def _plain(label: str) -> str:
    """A label for comparing: without its required mark."""
    return normalise(re.sub(r"[*✱∗＊]|\(required\)|\brequired\s*$", " ", label, flags=re.I), "")


def unread_labels(scope, read) -> list[str]:
    """The labels marked required on the page that are none of the fields read."""
    known = {_plain(label) for label in read}
    return [label for label in scope.evaluate(_MARKED) if _plain(label) not in known]


def evaluate(controls, submit: list[dict], readbacks: Iterable[bool], frame: list[str] | None = None, *,
             read: Iterable[str] | None = None, earlier_pages: Iterable[bool] = ()) -> dict:
    """Judge the page as it stands now. Ready means ready on the LAST page, with nothing left out.

    ``submit`` locates the final button, ``readbacks`` holds one result per filled field, ``frame`` is
    the form's frame path. ``read`` holds the labels of every field the agent knows, filled or open; without
    it nobody can say that nothing was missed. ``earlier_pages`` says for each page left behind whether its
    required fields were filled. A check that cannot be made is False.
    """

    def check(test) -> bool:
        try:
            return bool(test())
        except Exception:
            return False

    def submit_reached() -> bool:
        found = controls.find_final(submit, frame)
        name = found.evaluate("e => (e.getAttribute('aria-label') || e.value || e.textContent || '').trim()")
        return not _NEXT.fullmatch(" ".join(name.split()))

    def last_page() -> bool:
        if controls.announces_more(frame):  # whatever the button says, another page follows
            return False
        return not any(_NEXT.fullmatch(name) for name in controls.scope(frame).evaluate(_BUTTONS))

    def nothing_unread() -> bool:
        return not unread_labels(controls.scope(frame), read)

    result = {
        "required_filled": check(lambda: all(list(earlier_pages))
                                 and controls.scope(frame).evaluate(_EMPTY_REQUIRED) == []),
        "nothing_unread": check(nothing_unread),
        "last_page": check(last_page),
        "readback_equal": check(lambda: all(list(readbacks))),
        "no_visible_errors": check(lambda: controls.scope(frame).evaluate(_VISIBLE_ERRORS) == 0),
        "submit_reached": check(submit_reached),
        "submit_not_pressed": check(lambda: controls.blocked_submits() == 0),
    }
    return {"ok": all(result.values()), **result}
