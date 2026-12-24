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
  // The person sends it themselves (ini-51r.42): only in the script made by send_barrier, and only after it
  // was armed with its token. A page can always send by its own fetch: this guards against accidents.
  const sendToken = null;
  let armed = false, pending = 0, shut = false, lastKey = null, lastHand = 0;
  const open = () => armed && !shut && Date.now() - pending > 30000;
  const onButton = n => !!(n && n.matches && n.matches('button, input[type=submit], input[type=image], input[type=button], a, [role=button]'));
  const tell = what => { if (window.__hireloopHand) window.__hireloopHand(what); };
  if (sendToken) {
    Object.defineProperty(window, '__hireloopArm', {value: t => {
      if (t !== sendToken) return;
      if (!armed && window === window.top) say('Yours now: check it, then press the button yourself.');
      armed = true; pending = 0;
    }});
    document.addEventListener('DOMContentLoaded', () => { if (!armed && window === window.top) say('Still filling, please wait.'); });
    Object.defineProperty(window, '__hireloopShut', {value: () => { shut = true; }});  // it can only tighten
    Object.defineProperty(window, '__hireloopPending', {value: () => { pending = Date.now(); }});  // likewise
    Object.defineProperty(window, '__hireloopSay', {value: words => say(words)});
    // A socket opened while the form was filled is not heard from outside: its sending is told from here.
    const post = WebSocket.prototype.send;
    WebSocket.prototype.send = function (data) { if (armed && lastHand) tell('socket'); return post.call(this, data); };
    window.addEventListener('keydown', e => { if (e.isTrusted) { lastKey = {key: e.key, on: e.composedPath()[0], at: Date.now()}; tell('key'); } }, true);
  }
  const recentKey = () => lastKey && Date.now() - lastKey.at < 1000 ? lastKey : null;
  // A hand: the mouse; Enter or Space ON that button; or a click with no key at all (a screen reader). Enter
  // in a text box makes a trusted click on the button too, and that one is not.
  const isHand = (e, el) => {
    if (!e.isTrusted) return false;
    if (e.detail > 0) return true;
    const key = recentKey();
    return !key || (key.key === 'Enter' || key.key === ' ') && el.contains(key.on);
  };
  const maySend = () => {
    const key = recentKey();
    return open() && Date.now() - lastHand < 5000 && !(key && key.key === 'Enter' && !onButton(key.on));
  };
  const sending = () => { pending = Date.now(); tell('sending'); };  // a double click sends once
  const say = words => {
    let line = document.getElementById('hireloop-line');
    if (!line) {
      line = document.createElement('div');
      line.id = 'hireloop-line';
      line.style.cssText = 'position:fixed;left:0;right:0;top:0;z-index:2147483647;background:#ffe8a3;color:#000;padding:10px;text-align:center;font:16px sans-serif;pointer-events:none';
      document.documentElement.appendChild(line);
    }
    line.textContent = words;
  };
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
  const onSubmit = e => { if (!goesOn(e) && !answersCheck(e) && !maySend()) stop(e); };
  window.addEventListener('submit', onSubmit, true);
  // A plain Next may post only from this PC or for a real person. Otherwise the page's own script still runs,
  // and what it leaves to the browser to send is cancelled here.
  const onPage = e => {
    if (maySend()) { if (!e.defaultPrevented) sending(); return; }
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
  window.addEventListener('click', e => {
    const el = e.composedPath().find(onButton);
    if (armed && el && e.isTrusted) {
      if (!open()) {  // say why, or every link and button seems broken
        stop(e);
        say(shut ? 'Sent. This window is for reading now.' : 'Waiting for the site to answer.');
        return;
      }
      if (e.detail > 1) { stop(e); return; }  // a double click sends once
      if (isHand(e, el)) { lastHand = Date.now(); tell('hand'); return; }
      if (submitLike(e)) { stop(e); say('Press the button to send.'); return; }
    }
    if (submitLike(e) && !opens(e) && !ofCheck(e)) stop(e);
  }, true);
  for (const type of ['keydown', 'keyup', 'keypress'])
    window.addEventListener(type, e => { if ((e.key === 'Enter' || e.key === ' ') && submitLike(e) && !(open() && e.isTrusted) && !ofCheck(e)) stop(e); }, true);
  // A form with nothing in it a person could fill is a widget talking to its own site; said so in the record.
  // form.elements also holds the fields that stand outside their form; a picture button is in neither list.
  const members = Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'elements').get;
  const bare = form => [...members.call(form)].some(e => !(e.tagName === 'INPUT' && e.type === 'hidden'))
      || form.querySelector('input[type=image]') ? '' : ' of a form with no field';
  const send = HTMLFormElement.prototype.submit, request = HTMLFormElement.prototype.requestSubmit;
  HTMLFormElement.prototype.submit = function () {
    if (checkPage()) return send.call(this);
    if (maySend()) { sending(); return send.call(this); }
    blocked('script form.submit()' + bare(this), this);
  };
  HTMLFormElement.prototype.requestSubmit = function (by) {
    if (maySend()) return request.call(this, by);
    blocked('script form.requestSubmit()' + bare(this), this);
  };
})();
"""

# The same barrier with a portal's own check allowed to answer: for the help window, which nothing is typed in.
HELP_BARRIER = SUBMIT_BARRIER.replace("const helpWindow = false;", "const helpWindow = true;")


def send_barrier(token: str) -> str:
    """The barrier of the one window the person sends from (handover.py, nowhere else)."""
    return SUBMIT_BARRIER.replace("const sendToken = null;", f"const sendToken = {json.dumps(token)};")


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
