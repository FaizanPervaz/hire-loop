"""A cookie banner: decline what is optional, else close it. Never accept."""

from playwright.sync_api import Error

_FIND = """() => {
  const refuse = /^(reject|decline|deny|refuse)( all)?( (optional|unnecessary|non[- ]?(essential|necessary)))?( cookies)?$|^(use |allow |accept )?(only )?(strictly )?(necessary|essential)( cookies)?( only)?$|^continue without accepting$|^(reject|decline) (optional|non-essential).*$/i;
  const close = /^(close|dismiss|×|✕|x)$/i;
  const agrees = /^(accept|agree|allow|ok|got it|i understand|yes)\\b(?!.*(necessary|essential))/i;
  const banners = [...document.querySelectorAll('[id*=cookie i],[class*=cookie i],[id*=consent i],[class*=consent i],[role=dialog],[role=alertdialog],[aria-label*=cookie i]')]
    .concat([...document.querySelectorAll('div,section,aside,footer')].filter(e => getComputedStyle(e).position === 'fixed'))
    .filter(e => e.checkVisibility() && /cookie/i.test(e.textContent) && !e.querySelector('input[type=text],input[type=email],input[type=file],textarea'));
  if (!banners.length) return null;
  const buttons = banners.flatMap(b => [...b.querySelectorAll('button,[role=button],a,input[type=button]')])
    .filter(e => e.checkVisibility());
  const name = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ');
  for (const [kind, pattern] of [['declined', refuse], ['closed', close]]) {
    const found = buttons.find(e => !agrees.test(name(e)) && (pattern.test(name(e)) || pattern.test((e.getAttribute('aria-label') || '').trim())));
    if (found) { found.setAttribute('data-hireloop-cookie', ''); return kind; }
  }
  return 'left';
}"""


def dismiss(page, controls) -> str | None:
    """"declined", "closed", "left" (a banner with no safe button), or None when there is no banner."""
    try:
        kind = page.evaluate(_FIND)
        if kind in ("declined", "closed"):
            controls.click(page.locator("[data-hireloop-cookie]").first)
            page.wait_for_timeout(500)
        return kind
    except Exception as failure:  # the banner stays; SubmitRefused and a lost page included
        return "left" if not isinstance(failure, Error) else None
