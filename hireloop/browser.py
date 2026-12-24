"""Our own Chromium with a fresh profile."""

from contextlib import contextmanager
from typing import Iterator

from playwright.sync_api import Page, sync_playwright


SUBMIT_BARRIER = """
(() => {
  // What was cancelled is remembered by kind and element (tag, id, a few words of a button), never a value.
  const blocked = (how, el) => {
    window.__hireloopBlockedSubmits = (window.__hireloopBlockedSubmits || 0) + 1;
    const words = el && /^(BUTTON|A)$/.test(el.tagName) ? (el.innerText || '') : '';
    (window.__hireloopBlockedWhat = window.__hireloopBlockedWhat || []).push(how + (el && el.tagName
        ? ' ' + el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + ' ' + words.trim().slice(0, 40) : ''));
  };
  const stop = e => { e.preventDefault(); e.stopImmediatePropagation(); blocked(e.type, e.composedPath()[0]); };
  // A portal's own check for humans may post, in the help window only (systemdesign §15). A constant of the
  // script, not a global: no page can switch it on. Never on a page with a field an application could use.
  const helpWindow = false;
  const checkWords = ['are you a person', 'are you human', 'are you a human', 'are you a robot', 'verify you are human',
      'verify that you are human', 'checking your browser', 'i am not a robot', "i'm not a robot"];
  // Once a field an application could use was on any page of the window, nothing there may post any more: a
  // form of several steps shows its last step with no field, and the person may have filled the others by hand.
  const usable = 'textarea, select, [contenteditable=""], [contenteditable=true], [role=textbox], [role=combobox], '
      + 'input:not([type=hidden]):not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio])';
  let typedInto = false;
  Object.defineProperty(window, '__hireloopNoPost', {value: () => { typedInto = true; }});  // it can only tighten
  const everything = () => {
    const all = [];
    const walk = root => { for (const e of root.querySelectorAll('*')) { all.push(e); if (e.shadowRoot) walk(e.shadowRoot); } };
    walk(document);
    return all;
  };
  // A file box is usable also when it is not drawn: a button opens it. Other fields only when a person sees them.
  const isUsable = e => !!e.matches && e.matches(usable) && (e.type === 'file' || e.checkVisibility());
  const note = found => {
    if (!helpWindow || typedInto || !found) return;
    typedInto = true;
    if (window.__hireloopSawField) window.__hireloopSawField();  // for the pages that follow in this window
  };
  const look = () => { if (helpWindow && !typedInto) note(everything().some(isUsable)); };
  if (helpWindow) {
    for (const type of ['input', 'change']) window.addEventListener(type, e => note(isUsable(e.composedPath()[0])), true);
    for (const type of ['click', 'keydown', 'focusin']) window.addEventListener(type, look, true);
    document.addEventListener('DOMContentLoaded', () => {
      look();
      new MutationObserver(look).observe(document, {childList: true, subtree: true, attributes: true});
    });
  }
  // A challenge a person can see, or its words. The small badge many forms carry is none.
  const challenge = 'iframe[src*="recaptcha"][src*="bframe"], iframe[src*="hcaptcha"][src*="challenge"], '
      + 'iframe[src*="captcha-delivery.com/captcha"]';
  const checkPage = () => {
    if (!helpWindow) return false;
    look();
    if (typedInto) return false;
    const words = ((document.body || {}).innerText || '').toLowerCase();
    return everything().some(e => e.matches(challenge)
        && e.checkVisibility({visibilityProperty: true, opacityProperty: true}) && e.getBoundingClientRect().width > 1)
        || checkWords.some(w => words.includes(w));
  };
  const harmless = el => !!el && ![el.getAttribute('aria-label'), el.innerText, el.value, el.title]
      .some(n => /appl(y|ication)/i.test(n || ''));
  const answersCheck = e => !!e.submitter && harmless(e.submitter) && checkPage();
  // A form of several pages posts itself to go on: only when the button that does it is plainly Next.
  const goesOn = e => !!window.__hireloopGo && !!e.submitter && onward.test(
      (e.submitter.getAttribute('aria-label') || e.submitter.innerText || e.submitter.value || '').trim());
  const onSubmit = e => { if (!goesOn(e) && !answersCheck(e)) stop(e); };
  window.addEventListener('submit', onSubmit, true);
  // A plain Next may post only from this PC or for a real person. Otherwise the page's own script still runs,
  // and what it leaves to the browser to send is cancelled here.
  const onPage = e => {
    if (e.defaultPrevented || location.hostname === '127.0.0.1' || window.__hireloopMayPost || answersCheck(e)) return;
    e.preventDefault();
    window.__hireloopStoppedPages = (window.__hireloopStoppedPages || 0) + 1;
  };
  window.addEventListener('submit', onPage);
  // A submit event does not leave a shadow root, so the window never hears it: every root gets the same two,
  // the roots a script makes and the ones the page is served with.
  const guard = root => { root.addEventListener('submit', onSubmit, true); root.addEventListener('submit', onPage); };
  const attach = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (init) { const root = attach.call(this, init); guard(root); return root; };
  const served = root => { for (const e of root.querySelectorAll('*')) if (e.shadowRoot) { guard(e.shadowRoot); served(e.shadowRoot); } };
  document.addEventListener('DOMContentLoaded', () => served(document));
  // A button can also send by script, with no submit event: its clicks and keys are cancelled too.
  const sends = /submit|finish|complete|confirm|\\bsend\\b|\\bapply\\b|\\bhand in\\b/i, onward = /^\\s*(next|next step|continue|save and continue|save & continue|proceed)\\s*$/i;
  const pressed = e => e.composedPath().find(n => n.matches && n.matches('button, input[type=submit], input[type=image], input[type=button], a, [role=button]'));
  const submitLike = e => {
    const el = pressed(e);
    if (!el) return false;
    const names = [el.getAttribute('aria-label'), el.innerText, el.tagName === 'INPUT' ? el.value : '', el.title]
        .map(n => (n || '').trim()).filter(Boolean);
    if (names.some(n => sends.test(n))) return true;
    const submits = !!el.form && (el.type === 'submit' || el.type === 'image');
    return submits && !names.some(n => onward.test(n));
  };
  // One exception, for opening a form: a plain Apply in no form, while no application field is on the page.
  // It ends for good at the agent's first fill. The seal is set before any script of the page runs and can only
  // close: a page that calls it tightens the barrier.
  let sealed = false;
  Object.defineProperty(window, '__hireloopSeal', {value: () => { sealed = true; }});
  const opens = e => !sealed && e.composedPath().some(n => n.matches && n.matches('button, a, [role=button]')
      && /^\\s*(apply|apply now|apply for this job)\\s*$/i.test(n.getAttribute('aria-label') || n.innerText || '')
      && !n.form && !n.closest('form'))
      && ![...document.querySelectorAll('input[type=email], textarea')].some(f => f.checkVisibility());
  const ofCheck = e => harmless(pressed(e)) && checkPage();
  window.addEventListener('click', e => { if (submitLike(e) && !opens(e) && !ofCheck(e)) stop(e); }, true);
  for (const type of ['keydown', 'keyup', 'keypress'])
    window.addEventListener(type, e => { if ((e.key === 'Enter' || e.key === ' ') && submitLike(e) && !ofCheck(e)) stop(e); }, true);
  // A form with nothing in it a person could fill is a widget talking to its own site; said so in the record.
  // form.elements also holds the fields that stand outside their form; a picture button is in neither list.
  const members = Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'elements').get;
  const bare = form => [...members.call(form)].some(e => !(e.tagName === 'INPUT' && e.type === 'hidden'))
      || form.querySelector('input[type=image]') ? '' : ' of a form with no field';
  const send = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (checkPage()) return send.call(this);
    blocked('script form.submit()' + bare(this), this);
  };
  HTMLFormElement.prototype.requestSubmit = function () { blocked('script form.requestSubmit()' + bare(this), this); };
})();
"""

# The same barrier with a portal's own check allowed to answer: for the help window, which nothing is typed in.
HELP_BARRIER = SUBMIT_BARRIER.replace("const helpWindow = false;", "const helpWindow = true;")


@contextmanager
def open_page(headed: bool = False) -> Iterator[Page]:
    """Yield a page in a new browser context: no cookies, no history, nothing of the user's.

    Every document gets the script that cancels form submission.
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
            context.add_init_script(SUBMIT_BARRIER)
            yield context.new_page()
        finally:
            browser.close()
