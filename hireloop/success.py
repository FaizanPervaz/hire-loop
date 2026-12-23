"""success.evaluate(): the one definition of success for both agents (spec §5)."""

from typing import Iterable

_EMPTY_REQUIRED = """() => {
  const seen = new Set(), empty = [];
  for (const e of document.querySelectorAll('input, textarea, select, fieldset')) {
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
    const filled = many ? !!many.querySelector('input:checked')
        : box ? !!box.querySelector('.select__single-value, .select__multi-value__label')
        : e.type === 'checkbox' || e.type === 'radio' ? e.checked
        : e.type === 'file' ? e.files.length > 0 : (e.value || '').trim() !== '';
    if (!filled) empty.push(e.id || e.name || e.tagName);
  }
  return empty;
}"""

_VISIBLE_ERRORS = """() => [...document.querySelectorAll('[aria-invalid=true], [id$=-error], [role=alert]')]
  .filter(e => e.checkVisibility() && (e.getAttribute('aria-invalid') === 'true' || e.textContent.trim()))
  .length"""


def evaluate(controls, submit: list[dict], readbacks: Iterable[bool], frame: list[str] | None = None) -> dict:
    """Judge the page as it stands now.

    ``submit`` locates the final button, ``readbacks`` holds one result per filled field, ``frame`` is
    the form's frame path. A check that cannot be made is False.
    """

    def check(test) -> bool:
        try:
            return bool(test())
        except Exception:
            return False

    def submit_reached() -> bool:
        controls.find(submit, frame)
        return True

    result = {
        "required_filled": check(lambda: controls.scope(frame).evaluate(_EMPTY_REQUIRED) == []),
        "readback_equal": check(lambda: all(list(readbacks))),
        "no_visible_errors": check(lambda: controls.scope(frame).evaluate(_VISIBLE_ERRORS) == 0),
        "submit_reached": check(submit_reached),
        "submit_not_pressed": check(lambda: controls.blocked_submits() == 0),
    }
    return {"ok": all(result.values()), **result}
