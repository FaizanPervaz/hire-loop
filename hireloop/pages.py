"""The structure of a portal's page, cleaned: what is there and in what order, never what is in it."""

import hashlib
import json
from pathlib import Path

from playwright.sync_api import Frame

# Attributes that describe a control. Values, links, scripts, styles and hidden inputs are never read.
_WALK = """() => {
  const clean = t => (t || '').replace(/\\s+/g, ' ').trim().slice(0, 300);
  const own = e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ');
  const out = [];
  for (const e of document.querySelectorAll('form, fieldset, legend, label, input, select, option, textarea, button, a, h1, h2, h3, [role]')) {
    const tag = e.tagName.toLowerCase(), item = {tag};
    if (tag === 'input' && e.type === 'hidden') continue;
    for (const name of ['id', 'name', 'type', 'role', 'for', 'data-testid', 'data-automation-id'])
      if (e.hasAttribute(name)) item[name] = clean(e.getAttribute(name)).split('?')[0];
    if (e.required || e.getAttribute('aria-required') === 'true') item.required = true;
    if (!['input', 'select', 'textarea', 'form', 'fieldset'].includes(tag)) {
      const text = clean(['label', 'legend', 'button', 'a', 'option', 'h1', 'h2', 'h3'].includes(tag) ? e.textContent : own(e));
      if (text) item.text = text;
    }
    out.push(item);
  }
  return out;
}"""


def structure(frame: Frame) -> dict:
    """The cleaned structure of the frame that holds the form, without its address's query."""
    return {"schema": 1, "host": frame.url.split("?")[0].split("#")[0][:200], "elements": frame.evaluate(_WALK)}


def save(shape: dict, directory: Path | str, personal: list[str]) -> Path | None:
    """One file per distinct shape. None, and nothing written, when a personal value stands in it."""
    text = json.dumps(shape, ensure_ascii=False, indent=1, sort_keys=True)
    lowered = text.casefold()
    if any(value and value.casefold() in lowered for value in personal):
        return None
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}.json"
    if not path.exists():
        path.write_text(text, encoding="utf-8", newline="\n")
    return path
