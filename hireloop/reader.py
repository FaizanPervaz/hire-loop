"""Page to list[Field]. Reads only: no clicks, no typing."""

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Frame, Page

from hireloop.text import normalise
from hireloop.types import Field, Locator, Option

_SCAN = r"""() => {
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  const textOf = ids => clean((ids || '').split(' ').map(i => (document.getElementById(i) || {}).textContent || '').join(' '));
  // A label beside the box but not tied to it: the closest block that holds this control and no other.
  const nearby = e => {
    for (let n = e.parentElement, i = 0; n && i < 4; n = n.parentElement, i++) {
      if (n.querySelectorAll('input:not([type=hidden]),textarea,select').length > 1) return null;
      const found = n.querySelector('label, legend');
      if (found && !found.control) return found;
    }
    return null;
  };
  // Text as a person sees it: what stands inside an icon for old browsers is not part of the label.
  const words = n => { const copy = n.cloneNode(true); copy.querySelectorAll('svg, textarea, select, [contenteditable]').forEach(s => s.remove()); return copy.textContent; };
  // A box drawn over the real one: the wrapper that says it is a box is what a person sees and clicks.
  const drawn = e => (e.type === 'checkbox' || e.type === 'radio') && e.closest('[role=checkbox], [role=radio]');
  const labelOf = e => clean(textOf(e.getAttribute('aria-labelledby'))
      || (e.labels && e.labels[0] && words(e.labels[0]))
      || e.getAttribute('aria-label') || (nearby(e) || {}).textContent || e.getAttribute('placeholder'));
  const groupOf = e => e.closest('fieldset, [role=group], [role=radiogroup]');
  // A group's heading: its legend, or a label of its own that names no control.
  const heading = g => g && (g.querySelector(':scope > legend')
      || [...g.querySelectorAll(':scope > label')].find(l => !l.control));
  const groupLabel = g => !g ? '' : clean((heading(g) || {}).textContent
      || textOf(g.getAttribute('aria-labelledby')) || g.getAttribute('aria-label'));
  const shown = e => {
    if (e.closest('[aria-hidden=true]') || e.disabled) return false;
    if (!e.checkVisibility({visibilityProperty: true})) return false;
    const r = e.getBoundingClientRect();
    return r.right + window.scrollX > 0 && r.bottom + window.scrollY > 0;
  };
  const clear = e => e.checkVisibility({opacityProperty: true}) && e.getBoundingClientRect().width > 1;
  // Styled file, radio and checkbox inputs are hidden on purpose; their label or wrapper is what shows.
  const visible = e => {
    // "Autofill from resume" boxes fill other fields from a file: never used, so not a question.
    if (e.type === 'file') for (let n = e.parentElement, i = 0; n && i < 3; n = n.parentElement, i++) {
      if (n.querySelectorAll('input:not([type=hidden]),textarea,select').length > 1) break;
      if (/auto-?fill/i.test(n.textContent)) return false;
    }
    if (e.type === 'file') return !e.closest('[aria-hidden=true]') && !!e.parentElement
        && (groupOf(e) || e.parentElement).checkVisibility({visibilityProperty: true});
    const box = drawn(e);
    if (box && !e.disabled && shown(box) && clear(box)) return true;
    if (e.type === 'radio' || e.type === 'checkbox')
      return shown(e) && (clear(e) || [...(e.labels || [])].some(clear));
    return shown(e) && clear(e);
  };
  // Lever puts each question in a card of its own, outside any label or legend of the controls.
  const question = e => clean((((e.closest('.application-question') || document.createElement('div'))
      .querySelector('.application-label')) || {}).textContent);
  // An option is ticked by id. One without an id would otherwise be named by its value ("Yes"), which names nothing.
  const identify = (m, n) => m.id || (m.name && (m.id = 'hireloop-' + m.name + '-' + n)) || m.value;
  const STAR = /[*✱∗＊]/, STRICT = /([*✱∗＊]\s*(required)?|\(required\)|\[required\])\s*[:.]?\s*$|^\s*[*✱∗＊]/i;
  // The bare word counts at the end of a short label ("Phone required"), never in a sentence or an answer option.
  const bare = t => /\brequired\s*[:.]?\s*$/i.test(t) && t.trim().split(/\s+/).length <= 5;
  const isOption = l => (l.control && /radio|checkbox/.test(l.control.type)) || !!l.querySelector('input[type=radio],input[type=checkbox]');
  const ENDS = {test: t => STRICT.test(t) || bare(t)};
  const flagged = n => /(^|[\s_-])(is-)?required($|[\s_-])/i.test(typeof n.className === 'string' ? n.className : '')
      || n.getAttribute('aria-required') === 'true';
  const starAfter = n => ['::before', '::after'].some(side => STAR.test(getComputedStyle(n, side).content));
  // The block that belongs to this question alone: the widest ancestor holding no other question's control.
  const ownBlock = members => {
    let block = members[0];
    for (let n = block.parentElement, i = 0; n && i < 5 && n !== document.body && n.tagName !== 'FORM';
         n = n.parentElement, i++) {
      const others = [...n.querySelectorAll('input:not([type=hidden]),textarea,select')]
          .filter(c => !members.includes(c) && !['submit', 'button'].includes(c.type));
      if (others.length) break;
      block = n;
    }
    return block;
  };
  // A star the stylesheet draws is as much a mark as one in the text.
  const drawnStar = n => ['::before', '::after'].some(
      part => /^["']\s*[*✱∗＊]\s*["']$/.test(getComputedStyle(n, part).content));
  // A sign in the block that is not the text of the label itself: a lone star or "required", a marked class.
  const marked = block => [block, ...block.querySelectorAll('*')].some(n => flagged(n) || drawnStar(n)
      || (!n.children.length && /^\s*([*✱∗＊]|\(?required\)?)\s*$/i.test(n.textContent))
      || (['LABEL', 'LEGEND'].includes(n.tagName) && (starAfter(n) || (isOption(n) ? STRICT : ENDS).test(clean(n.textContent)))));
  // Some systems give every box its own name: boxes in one block under one heading are one question.
  const sharedHeading = e => {
    for (let n = e.parentElement, i = 0; n && i < 4 && n !== document.body && n.tagName !== 'FORM';
         n = n.parentElement, i++) {
      if (n.querySelector('input:not([type=checkbox]):not([type=hidden]), textarea, select')) return null;
      const boxes = [...n.querySelectorAll('input[type=checkbox]')].filter(visible);
      if (boxes.length < 2) continue;
      const head = [...n.querySelectorAll('legend, label')].find(l => !l.control && !l.querySelector('input'));
      // A long box text is an agreement: each is judged on its own words.
      if (!head || boxes.some(b => clean(labelOf(b)).length > 80)) return null;
      return {boxes, head};
    }
    return null;
  };
  const joined = new Set();
  const ownBlockOf = e => {
    let block = e;
    for (let n = e.parentElement, i = 0; n && i < 3 && n !== document.body && n.tagName !== 'FORM';
         n = n.parentElement, i++) {
      if ([...n.querySelectorAll('input:not([type=hidden]),textarea,select')].some(c => c !== e)) break;
      block = n;
    }
    return block;
  };
  // A question written as plain text above its controls, with no label or legend to say so.
  const plainHeading = members => {
    for (let n = members[0].parentElement, i = 0; n && i < 3 && n !== document.body && n.tagName !== 'FORM';
         n = n.parentElement, i++) {
      if ([...n.querySelectorAll('input:not([type=hidden]),textarea,select')].some(c => !members.includes(c))) break;
      if (!members.every(m => n.contains(m))) continue;
      const head = [...n.children].find(c => !c.querySelector('input,textarea,select,button')
          && !['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'LABEL', 'SCRIPT'].includes(c.tagName) && clean(c.textContent));
      if (head) return clean(head.textContent);
    }
    return '';
  };
  const skip = ['hidden', 'submit', 'button', 'reset', 'image', 'password'];
  const out = [], groups = new Set();
  let section = '';
  // A drawn role=checkbox or radio is the control a person uses, even when the input inside it is hidden.
  const DRAWN = '[role=checkbox]:not(input), [role=radio]:not(input):not(button), [role=switch]:not(input)';
  const EDITABLE = '[contenteditable=true]:not(input):not(textarea), [role=textbox]:not(input):not(textarea)';
  // Components keep controls in shadow roots: open ones are read, in the order they stand.
  const everywhere = (root, wanted, found = []) => {
    for (const e of root.querySelectorAll('*')) {
      if (e.matches(wanted)) found.push(e);
      if (e.shadowRoot) everywhere(e.shadowRoot, wanted, found);
    }
    return found;
  };
  for (const e of everywhere(document, 'h1,h2,h3,input,textarea,select,' + DRAWN + ',' + EDITABLE)) {
    if (/^H\d$/.test(e.tagName)) { section = clean(e.textContent); continue; }
    if (e.matches(DRAWN)) {
      const inner = e.querySelector('input');
      if ((inner && visible(inner)) || !shown(e) || !clear(e)) continue;
      const label = labelOf(e);
      if (!label) continue;
      if (inner) joined.add(inner);
      if (!e.id) e.id = 'hireloop-box-' + out.length;
      const role = e.getAttribute('role');
      out.push({label, control: role === 'switch' ? 'checkbox' : role, placed: true, options: [], section, help: '', id: e.id,
          name: '', accept: null, max: null, required: e.getAttribute('aria-required') === 'true'
              || (!!inner && inner.required) || ENDS.test(label) || marked(ownBlock(inner ? [e, inner] : [e]))});
      continue;
    }
    if (e.matches(EDITABLE)) {
      const label = labelOf(e) || plainHeading([e]);
      if (!label || !shown(e) || !clear(e)) continue;
      if (!e.id) e.id = 'hireloop-text-' + out.length;
      out.push({label, control: 'textarea', placed: true, options: [], section, help: '', id: e.id, name: '',
          accept: null, max: null, required: e.getAttribute('aria-required') === 'true' || ENDS.test(label)
              || marked(ownBlock([e]))});
      continue;
    }
    if (skip.includes(e.type) || !visible(e) || joined.has(e)) continue;
    const tag = e.tagName.toLowerCase(), group = groupOf(e);
    let control = tag === 'textarea' ? 'textarea'
        : tag === 'select' ? (e.multiple ? 'multiselect' : 'select')
        : e.getAttribute('role') === 'combobox'
          ? (e.closest('.select__value-container--is-multi') ? 'multiselect' : 'combobox')
        : ['file', 'radio', 'checkbox', 'date'].includes(e.type) ? e.type : 'text';
    // A text box with a list of its own takes only what is picked from it, whatever can be typed.
    // A phone, e-mail or number box is typed: the list beside a phone box is its country picker.
    if (control === 'text' && ['text', 'search'].includes(e.type) && (['list', 'both'].includes(e.getAttribute('aria-autocomplete'))
        || (tag === 'input' && ownBlockOf(e).querySelector('[role=listbox]')))) control = 'typeahead';
    let label = labelOf(e), members = [e];
    if (control === 'radio' || control === 'checkbox') {
      const same = e.name ? [...document.querySelectorAll('input[name="' + CSS.escape(e.name) + '"]')].filter(visible) : [e];
      if (same.length > 1 || control === 'radio') {
        if (groups.has(e.name)) continue;
        groups.add(e.name);
        members = same;
        if (control === 'checkbox') control = 'checkbox_group';
        label = question(e) || groupLabel(group) || plainHeading(members) || label;
      } else {
        const together = sharedHeading(e);
        if (together) {
          members = together.boxes;
          members.forEach(b => joined.add(b));
          control = 'checkbox_group';
          label = clean(together.head.textContent);
        }
      }
    }
    if (control === 'file') label = groupLabel(group) || label || plainHeading(members);
    // A lone box keeps its own words: they are what is agreed to. The card's label is read as help.
    const card = question(e), lone = control === 'checkbox';
    if (card && !lone && !['radio', 'checkbox_group'].includes(control)) label = card;
    const options = tag === 'select'
        ? [...e.options].filter(o => o.value !== '').map(o => [clean(o.textContent), o.value])
        : control === 'radio' || control === 'checkbox_group' ? members.map((m, n) => [labelOf(m), identify(m, n)]) : [];
    const required = members.some(m => m.required) || e.getAttribute('aria-required') === 'true'
        || (!!drawn(e) && drawn(e).getAttribute('aria-required') === 'true')
        || /required/i.test((nearby(e) || {}).className || '')
        || /required/i.test((heading(group) || {}).className || '')
        || ENDS.test(groupLabel(group))  // "Name (required)" over First and Last
        || (!!group && group.getAttribute('aria-required') === 'true') || ENDS.test(label)
        || marked(ownBlock(members))
        || members.some(m => [...(m.labels || [])].some(l => flagged(l) || starAfter(l)));
    // Whether a mark, had there been one, would have been seen: the field has words of its own on the page.
    const placed = !!(e.labels && e.labels.length) || !!e.getAttribute('aria-labelledby') || !!nearby(e)
        || (members.length > 1 && !!groupLabel(group)) || !!question(e);
    const help = clean((e.getAttribute('aria-describedby') || '').split(' ')
        .filter(i => !/(error|placeholder)$/.test(i)).map(i => (document.getElementById(i) || {}).textContent || '').join(' ')
        + (lone && card && card !== label ? ' ' + card : ''))
        // A box in a named group asks under that name: "First" means little without "Name" above it.
        || (['text', 'textarea'].includes(control) && groupLabel(group) !== label ? groupLabel(group) : '');
    if (!e.id && !e.name) e.id = 'hireloop-field-' + out.length;  // the only way to find it again
    out.push({label, control, required, placed, options, section, help, id: e.id, name: e.name || '',
        accept: e.getAttribute('accept'), max: e.maxLength > 0 ? e.maxLength : null});
  }
  // A question answered by two buttons, Yes and No, with no input behind them that shows.
  for (const yes of document.querySelectorAll('button[type=button]')) {
    const no = yes.nextElementSibling;
    if (clean(yes.textContent) !== 'Yes' || !no || no.tagName !== 'BUTTON' || clean(no.textContent) !== 'No'
        || !shown(yes)) continue;
    let block = yes.parentElement, found = null;
    for (let i = 0; block && i < 3 && !found; block = block.parentElement, i++) found = block.querySelector('label, legend');
    const label = found ? clean(found.textContent) : '';
    const n = out.length;
    for (const [button, side] of [[yes, 'yes'], [no, 'no']]) if (!button.id) button.id = 'hireloop-' + side + '-' + n;
    out.push({label, control: 'radio', placed: !!found,
        required: !!found && (/required/i.test(found.className) || ENDS.test(label)),
        options: [['Yes', yes.id], ['No', no.id]], section: '', help: '', id: '', name: '', accept: null, max: null});
  }
  // Lists opened by a button (no input behind them), and marked questions with nothing here to operate.
  const OPENS = 'button[aria-haspopup], [aria-haspopup=listbox], [role=combobox]:not(input):not(select), '
      + 'button[aria-expanded], button[aria-required][aria-labelledby]';
  const ANY = 'input:not([type=hidden]), textarea, select, [role=combobox], button';
  const near = (e, wanted) => {
    for (let n = e.parentElement, i = 0; n && i < 3 && n !== document.body && n.tagName !== 'FORM';
         n = n.parentElement, i++) {
      const found = n.querySelector(wanted);
      if (found) return found;
    }
    return null;
  };
  const taken = new Set();
  for (const e of document.querySelectorAll(OPENS)) {
    // A screen-reader proxy input beside the button is not a box anyone types in.
    const box = near(e, 'input:not([type=hidden]):not([type=file]), textarea, select');
    // A button that opens a dialog (a country picker beside a phone box) is no list of this question's answers.
    if (e.getAttribute('aria-haspopup') === 'dialog' || !shown(e) || (box && visible(box))) continue;
    // What the button holds is its answer, not its question: a picked value would otherwise rename it.
    const named = (e.getAttribute('aria-labelledby') || '').split(' ')
        .filter(i => i && i !== e.id && !e.contains(document.getElementById(i))).join(' ');
    const tag = (e.id && document.querySelector('label[for="' + CSS.escape(e.id) + '"]')) || near(e, 'label, legend');
    const label = clean(textOf(named) || (tag || {}).textContent);
    if (!label) continue;  // a menu or an accordion, not a question
    if (tag) taken.add(tag);
    if (!e.id) e.id = 'hireloop-list-' + out.length;
    if (!('hireloopBlank' in e.dataset)) e.dataset.hireloopBlank = e.innerText;  // before anything is filled
    out.push({label, control: 'combobox', placed: true, required: e.getAttribute('aria-required') === 'true'
            || ENDS.test(label) || marked(ownBlock([e])), options: [], section: '', help: '', id: e.id, name: '',
        accept: null, max: null});
  }
  for (const tag of document.querySelectorAll('label, legend')) {
    const label = clean(tag.textContent);
    if (taken.has(tag) || tag.control || !ENDS.test(label) || !tag.checkVisibility()) continue;
    if (tag.querySelector(ANY) || near(tag, ANY) || (tag.tagName === 'LEGEND' && tag.parentElement.querySelector(ANY)))
      continue;
    if (!tag.id) tag.id = 'hireloop-unread-' + out.length;
    out.push({label, control: 'unsupported', placed: true, required: true, options: [], section: '', help: '',
        id: tag.id, name: '', accept: null, max: null});
  }
  // Never "optional" for want of a sign: where nothing is marked, or where the page marks and a field has
  // no words a mark could sit on, it is unknown, and treated as required.
  const note = /[*✱∗＊]\s*(=|:|indicates|denotes|marks|means|are|is)?\s*(an? )?(required|mandatory)/i
      .test((document.body || {}).innerText || '');
  const any = out.some(f => f.required);
  const marks = note || any;
  for (const f of out) {
    // A page that says what its star means has placed every labelled field, marked or not.
    f.unsure = !f.required && ((!any && !note) || (marks && !f.placed));
    f.required = f.required || f.unsure;
  }
  return out;
}"""


def _frame_path(frame: Frame) -> tuple[str, ...] | None:
    """CSS path of iframes from the main page to frame; None when a frame is hidden or has gone away."""
    try:
        return _walk_frames(frame)
    except PlaywrightError:  # pages replace frames while they load: a frame that left holds nothing
        return None


def _walk_frames(frame: Frame) -> tuple[str, ...] | None:
    """CSS path of iframes from the main page to frame; None when a frame is hidden."""
    path: list[str] = []
    while frame.parent_frame:
        element = frame.frame_element()
        if not element.is_visible():
            return None
        ident, name = element.get_attribute("id"), element.get_attribute("name")
        if ident:
            path.insert(0, f"iframe#{ident}")
        elif name:
            path.insert(0, f'iframe[name="{name}"]')
        else:
            src = element.get_attribute("src")
            path.insert(0, f'iframe[src="{src}"]' if src else "iframe")
        frame = frame.parent_frame
    return tuple(path)


def _scan(frame: Frame) -> list:
    """The raw fields of a frame; none for a frame that has gone or has no body.

    A page that is replacing itself has no body for a moment, so a missing one is waited for once.
    """
    try:
        if not frame.evaluate("() => !!document.body"):
            frame.page.wait_for_timeout(1500)
        return frame.evaluate(_SCAN)
    except PlaywrightError as error:
        if frame.is_detached() or "detached" in str(error):
            return []
        raise


def read_fields(page: Page, company: str, page_index: int = 0) -> list[Field]:
    """Every visible field, main page first, then frames. Options of custom dropdowns are not read."""
    fields: list[Field] = []
    seen: dict[str, int] = {}
    for frame in page.frames:
        path = _frame_path(frame)
        if path is None:
            continue
        found = _scan(frame)
        for raw in found:
            key = normalise(raw["label"], company)
            locators = [Locator(by, raw[by]) for by in ("id", "name") if raw[by]]
            if raw["label"]:
                locators.append(Locator("label", raw["label"]))
            fields.append(Field(
                key=key, label=raw["label"], control=raw["control"], section=raw["section"], help=raw["help"],
                page={"index": page_index, "id": None},
                required=raw["required"], unsure=raw["unsure"], options=tuple(Option(*o) for o in raw["options"]),
                options_complete=raw["control"] not in ("combobox", "multiselect"),
                locators=tuple(locators), frame=path, accept=raw["accept"], max_length=raw["max"],
                occurrence=seen.get(key, 0)))
            seen[key] = seen.get(key, 0) + 1
    return fields
