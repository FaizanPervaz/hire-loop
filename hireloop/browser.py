"""Our own Chromium with a fresh profile."""

import json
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
  // The window the person signs in in (step 2, G4 to G10): a constant of signin_barrier, not a global. What may
  // send is judged by the form that holds the pressed button (without one: the page). No value is ever read.
  const portalHosts = null;
  const signIn = portalHosts !== null;
  const onPortal = () => signIn && portalHosts.some(h => location.hostname === h || location.hostname.endsWith('.' + h));
  const boxWas = new WeakSet();  // a password box shown as text is still one
  const banner = '[id*=cookie i], [class*=cookie i], [id*=consent i], [class*=consent i], [role=search]';
  const scopeOf = e => (e && (e.form || (e.closest && e.closest('form')))) || document;
  const kindOf = scope => {
    const all = sel => [...scope.querySelectorAll(sel)].filter(e => !e.closest(banner));
    const seen = e => e.checkVisibility();
    if (all('input[type=file]').length || all('textarea, [contenteditable=""], [contenteditable=true]').some(seen)) return null;
    const passwords = all('input').filter(e => (e.type === 'password' || boxWas.has(e)) && seen(e));
    const boxes = all('input').filter(e => !passwords.includes(e) && seen(e)
        && !['hidden', 'button', 'submit', 'reset', 'image', 'checkbox', 'radio', 'file', 'search'].includes(e.type));
    const choices = all('select, [role=combobox], [role=listbox], input[type=radio], [role=radio]').some(seen);
    if (choices) return null;
    if (passwords.length) return boxes.length <= 4 ? 'account' : null;
    const said = e => [e.getAttribute('autocomplete'), e.name, e.id].join(' ');
    if (boxes.length === 1) {
      const box = boxes[0];
      if (box.type === 'email' || box.type === 'tel' || /user|e-?mail|login|phone|\\btel\\b/i.test(said(box))) return 'address';
      if (/one-time-code/i.test(said(box)) || box.inputMode === 'numeric' || box.type === 'number') return 'code';
      return null;
    }
    return boxes.length >= 4 && boxes.length <= 8 && boxes.every(e => e.maxLength === 1) ? 'code' : null;
  };
  // Once a box outside those forms was typed into or picked in, nothing in this window sends any more (G8).
  const mayPost = scope => signIn && !typedInto && (!!kindOf(scope) || !onPortal()
      && !scope.querySelector('input[type=file], textarea'));
  const line = words => {
    let at = document.getElementById('hireloop-line');
    if (!at) {
      at = document.createElement('div');
      at.id = 'hireloop-line';
      at.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:#ffe8a3;color:#000;padding:10px;text-align:center;font:16px sans-serif;pointer-events:none';
      document.documentElement.appendChild(at);
    }
    at.textContent = words;
  };
  if (signIn) {
    // Only that a hand did something, never what: the window waits ten minutes from the last one (G12).
    for (const type of ['keydown', 'click'])
      window.addEventListener(type, e => { if (e.isTrusted && window.__hireloopActive) window.__hireloopActive(); }, true);
    window.addEventListener('focusin', e => { const at = e.composedPath()[0]; if (at.type === 'password') boxWas.add(at); }, true);
    for (const type of ['input', 'change']) window.addEventListener(type, e => {
      const at = e.composedPath()[0];
      if (typedInto || !e.isTrusted || !at.matches || !at.matches('input, select, textarea, [contenteditable], [role=textbox]')
          || at.type === 'search' || at.closest(banner) || kindOf(scopeOf(at))) return;
      typedInto = true;
      if (window.__hireloopSawField) window.__hireloopSawField();
      line('You typed into a form. Nothing in this window can be sent any more.');
    }, true);
  }
  const stepOn = /^\\s*(yes|no|not now|skip|continue|next|ok)\\s*$/i;
  // A form of several pages posts itself to go on: only when the button that does it is plainly Next.
  const goesOn = e => !!window.__hireloopGo && !!e.submitter && onward.test(
      (e.submitter.getAttribute('aria-label') || e.submitter.innerText || e.submitter.value || '').trim());
  const signSends = e => signIn && (mayPost(e.target) || !typedInto && !!e.submitter && onPortal()
      && stepOn.test(e.submitter.innerText || e.submitter.value || ''));
  const onSubmit = e => { if (!goesOn(e) && !answersCheck(e) && !signSends(e)) stop(e); };
  window.addEventListener('submit', onSubmit, true);
  // A plain Next may post only from this PC or for a real person. Otherwise the page's own script still runs,
  // and what it leaves to the browser to send is cancelled here.
  const onPage = e => {
    if (e.defaultPrevented || location.hostname === '127.0.0.1' || window.__hireloopMayPost || answersCheck(e) || signSends(e)) return;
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
  // In the sign-in window: the button of an account form, whatever it is called. Elsewhere on the portal only a
  // short list of ways onward and plain links work: a signed-in portal may hold a draft, ready to send (G9).
  const signClick = e => {
    const el = pressed(e);
    if (!el) return;
    if (mayPost(scopeOf(el))) return;
    const link = el.tagName === 'A' && !/^\\s*(#|javascript:|$)/i.test(el.getAttribute('href') || '');
    const name = el.getAttribute('aria-label') || el.innerText || el.value || '';
    if (link && !submitLike(e) || !typedInto && onPortal() && stepOn.test(name)) return;
    stop(e);
    if (!typedInto) line('You are signed in? Go back to hireloop and press Done.');
  };
  window.addEventListener('click', e => { if (signIn) return signClick(e); if (submitLike(e) && !opens(e) && !ofCheck(e)) stop(e); }, true);
  for (const type of ['keydown', 'keyup', 'keypress'])
    window.addEventListener(type, e => {
      if ((e.key === 'Enter' || e.key === ' ') && submitLike(e) && !ofCheck(e) && !(signIn && mayPost(scopeOf(pressed(e))))) stop(e);
    }, true);
  // A form with nothing in it a person could fill is a widget talking to its own site; said so in the record.
  // form.elements also holds the fields that stand outside their form; a picture button is in neither list.
  const members = Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'elements').get;
  const bare = form => [...members.call(form)].some(e => !(e.tagName === 'INPUT' && e.type === 'hidden'))
      || form.querySelector('input[type=image]') ? '' : ' of a form with no field';
  const send = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    if (checkPage() || mayPost(this)) return send.call(this);
    blocked('script form.submit()' + bare(this), this);
  };
  const request = HTMLFormElement.prototype.requestSubmit;
  HTMLFormElement.prototype.requestSubmit = function (by) {
    if (mayPost(this)) return request.call(this, by);
    blocked('script form.requestSubmit()' + bare(this), this);
  };
})();
"""

# The same barrier with a portal's own check allowed to answer: for the help window, which nothing is typed in.
HELP_BARRIER = SUBMIT_BARRIER.replace("const helpWindow = false;", "const helpWindow = true;")


def signin_barrier(portal) -> str:
    """The barrier of the window the person signs in in; ``portal``: the portal's own hosts (step 2)."""
    return SUBMIT_BARRIER.replace("const portalHosts = null;", f"const portalHosts = {json.dumps(sorted(portal))};")


@contextmanager
def open_page(headed: bool = False, barrier: str = SUBMIT_BARRIER) -> Iterator[Page]:
    """Yield a page in a new browser context: no cookies, no history, nothing of the user's.

    Every document gets the script that cancels form submission.
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not headed)
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
            context.add_init_script(barrier)
            yield context.new_page()
        finally:
            browser.close()
