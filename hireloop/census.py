"""An independent count of what a person could fill or tick, to catch what the reader did not list.

It shares no code with the reader on purpose: a box the reader cannot see for some reason must not
be invisible here for the same reason. In particular `aria-hidden` hides nothing from this count.
Anything it finds that no listed field accounts for is "could not read", and the run is not ready.
"""

_COUNT = r"""listed => {
  const FILLABLE = 'input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]),'
      + 'select,textarea,[contenteditable=true],button[aria-haspopup=listbox],'
      + ['checkbox', 'radio', 'switch', 'textbox', 'combobox', 'spinbutton', 'slider'].map(r => '[role=' + r + ']').join(',');
  const MARK = /[*✱∗＊]\s*(required)?\s*$|\(required\)\s*$|^\s*[*✱∗＊]/i;
  const drawn = e => {
    if (!e.checkVisibility({visibilityProperty: true})) return false;
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.right + window.scrollX > 0 && r.bottom + window.scrollY > 0;
  };
  // Seen by a person: itself, its label, or the small wrapper drawn in its place.
  const seen = e => drawn(e) || [...(e.labels || [])].some(drawn)
      || (e.matches('[type=checkbox],[type=radio],[type=file]') && !!e.parentElement && drawn(e.parentElement));
  const covered = new Set();
  for (const {by, value} of listed)
    for (const e of document.querySelectorAll('[' + (by === 'id' ? 'id' : 'name') + '="' + CSS.escape(value) + '"]'))
      covered.add(e);
  const accounted = e => [...covered].some(c => c === e || c.contains(e) || e.contains(c));
  // A stand-in (screen readers, form validation) sits in the same small block as a listed control.
  const standIn = e => !drawn(e) || e.getAttribute('aria-hidden') === 'true' || e.tabIndex < 0
      ? [e.parentElement, e.parentElement && e.parentElement.parentElement]
          .some(n => n && [...covered].some(c => n.contains(c))) : false;
  const near = e => {
    for (let n = e, i = 0; n && i < 5 && n !== document.body; n = n.parentElement, i++) {
      const text = (n.innerText || '').replace(/\s+/g, ' ').trim();
      if (text) return text.slice(0, 90);
    }
    return e.getAttribute('name') || e.tagName.toLowerCase();
  };
  const found = [];
  for (const e of document.querySelectorAll(FILLABLE))
    if (!e.disabled && seen(e) && !accounted(e) && !standIn(e)) found.push(near(e));
  // A required mark with nothing listed beside it: a question that is there and was not read.
  for (const tag of document.querySelectorAll('label,legend')) {
    const text = (tag.textContent || '').replace(/\s+/g, ' ').trim();
    if (!MARK.test(text) || !drawn(tag)) continue;
    let block = tag, holds = false;
    for (let i = 0; block && i < 4 && !holds && block.tagName !== 'FORM' && block !== document.body; i++) {
      holds = accounted(block) || (!!tag.control && covered.has(tag.control));
      block = block.parentElement;
    }
    if (!holds) found.push(text.slice(0, 90));
  }
  return [...new Set(found)];
}"""


def unlisted(scope, fields) -> list[str]:
    """The nearest text of everything fillable on the page that none of these read fields accounts for."""
    listed = [{"by": at.by, "value": at.value} for f in fields for at in f.locators if at.by in ("id", "name")]
    listed += [{"by": "id", "value": o.dom_id} for f in fields for o in f.options if o.dom_id]
    return scope.evaluate(_COUNT, listed)
