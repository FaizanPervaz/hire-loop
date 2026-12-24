"""An independent count of what a person could fill or tick, to catch what the reader did not list.

It shares no code with the reader on purpose: a box the reader cannot see for some reason must not
be invisible here for the same reason. In particular `aria-hidden` hides nothing from this count.
Anything it finds that no listed field accounts for is "could not read", and the run is not ready.
"""

_COUNT = r"""listed => {
  const FILLABLE = 'input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]),'
      + 'select,textarea,[contenteditable=true],button[aria-haspopup=listbox],'
      + ['checkbox', 'radio', 'switch', 'textbox', 'combobox', 'spinbutton', 'slider'].map(r => '[role=' + r + ']').join(',');
  const MARK = /[*✱∗＊]\s*(required)?\s*[:.]?\s*$|(\(required\)|\[required\])\s*[:.]?\s*$|^\s*[*✱∗＊]/i;
  const drawn = e => {
    if (!e.checkVisibility({visibilityProperty: true})) return false;
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.right + window.scrollX > 0 && r.bottom + window.scrollY > 0;
  };
  // Seen by a person: itself, its label, or the small wrapper drawn in its place.
  const seen = e => drawn(e) || [...(e.labels || [])].some(drawn)
      || (e.matches('[type=checkbox],[type=radio],[type=file]') && !!e.parentElement && drawn(e.parentElement));
  // Components keep their controls in shadow roots: every root is counted.
  const all = [], walk = root => { for (const e of root.querySelectorAll('*')) { all.push(e); if (e.shadowRoot) walk(e.shadowRoot); } };
  walk(document);
  const wanted = new Set(listed.map(x => x.by + '\n' + x.value));
  const covered = new Set(all.filter(e => wanted.has('id\n' + e.id) || wanted.has('name\n' + e.getAttribute('name'))));
  const accounted = e => [...covered].some(c => c === e || c.contains(e) || e.contains(c));
  // A stand-in (screen readers, form validation) sits in the same small block as a listed control.
  const standIn = e => e.matches('input,textarea,select')
      && (!drawn(e) || e.getAttribute('aria-hidden') === 'true' || e.getAttribute('tabindex') === '-1')
      ? [e.parentElement, e.parentElement && e.parentElement.parentElement]
          .some(n => n && [...covered].some(c => n.contains(c))) : false;
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  // The question's words: what names it, else the first block around it that says more than the control itself.
  const name = e => {
    const by = clean((e.getAttribute('aria-labelledby') || '').split(' ')
        .map(i => (e.getRootNode().getElementById(i) || {}).textContent || '').join(' '));
    const tag = clean([...(e.labels || [])].map(l => l.textContent).join(' '));
    if (by || tag) return (by || tag).slice(0, 90);
    const own = clean(e.innerText);
    for (let n = e.parentElement, i = 0; n && i < 5 && n !== document.body; n = n.parentElement, i++) {
      const text = clean(n.innerText);
      if (text && text !== own) return text.slice(0, 90);
    }
    return own || e.getAttribute('name') || e.tagName.toLowerCase();
  };
  // A list button in the page's own header, navigation or footer, outside any form: a language switcher.
  const chrome = e => e.tagName === 'BUTTON' && !!e.closest('header, nav, footer') && !e.closest('form');
  // "Autofill from resume" fills other boxes from a file and is never used: a file box alone in a block saying so.
  const autofill = e => {
    if (e.type !== 'file') return false;
    for (let n = e.parentElement, i = 0; n && i < 3; n = n.parentElement, i++) {
      if (n.querySelectorAll('input:not([type=hidden]),textarea,select').length > 1) return false;
      if (/auto-?fill/i.test(n.textContent)) return true;
    }
    return false;
  };
  const found = [];
  for (const e of all)
    if (e.matches(FILLABLE) && !e.disabled && seen(e) && !accounted(e) && !standIn(e) && !chrome(e) && !autofill(e)) found.push(name(e));
  // A required mark with nothing listed beside it: a question that is there and was not read.
  for (const tag of all.filter(e => e.matches('label,legend'))) {
    const text = clean(tag.textContent);
    const option = (tag.control && /radio|checkbox/.test(tag.control.type)) || !!tag.querySelector('input[type=radio],input[type=checkbox]');
    const short = !option && /\brequired\s*[:.]?\s*$/i.test(text) && text.split(' ').length <= 5;
    if (!(MARK.test(text) || short) || !drawn(tag)) continue;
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
