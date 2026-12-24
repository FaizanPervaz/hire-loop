"""The structure of a portal's page: what is there and in what order, never what is in it (systemdesign §14).

Kept by a list of what IS allowed. No value, no checked state, no script, no address query.
The capture and the check for personal values follow arch's prototype.
"""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Frame

# The same kinds of site as the agent's run; agent.SITE_HOSTS is checked against this in a test.
_SYSTEMS = {"greenhouse.io": "greenhouse", "lever.co": "lever", "ashbyhq.com": "ashby", "myworkdayjobs.com": "workday"}

_TAKE = r"""() => {
  const clean = t => (t || '').replace(/\s+/g, ' ').trim();
  // Long mixed codes are tokens: they say nothing and could be secret.
  const safe = (v, n = 120) => clean(v).slice(0, n).replace(/[A-Za-z0-9_-]{24,}/g, m => /\d/.test(m) && /[A-Za-z]/.test(m) ? '~' : m);
  const where = u => { try { const x = new URL(u, location.href); return x.host + x.pathname.replace(/[^/]{24,}/g, '~'); } catch { return ''; } };
  const host = u => { try { return new URL(u, location.href).host; } catch { return ''; } };
  const KEEP = ['id', 'name', 'type', 'role', 'for', 'required', 'aria-required', 'aria-label', 'aria-labelledby',
    'aria-describedby', 'placeholder', 'multiple', 'accept', 'maxlength', 'autocomplete', 'data-qa', 'data-testid', 'data-ui',
    'inputmode', 'pattern', 'min', 'max', 'step'];
  const SPEAKS = 'label, legend, option, button, h1, h2, h3, [role=option], [role=button], [role=tab], a[role=button]';
  const said = new Set([...document.querySelectorAll('[aria-labelledby],[aria-describedby]')].flatMap(e =>
    ((e.getAttribute('aria-labelledby') || '') + ' ' + (e.getAttribute('aria-describedby') || '')).split(' ')).filter(Boolean));
  const own = e => clean([...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' '));
  const walk = e => {
    if (['SCRIPT', 'STYLE', 'SVG', 'NOSCRIPT', 'TEMPLATE', 'IMG', 'VIDEO', 'CANVAS'].includes(e.tagName.toUpperCase())) return null;
    const node = {tag: e.tagName.toLowerCase()};
    for (const a of KEEP) if (e.hasAttribute(a)) node[a] = safe(e.getAttribute(a));
    if (e.tagName === 'FORM') node.action = where(e.action), node.method = e.method;
    if (e.tagName === 'IFRAME') node.src = where(e.src);
    if (e.type !== 'hidden' && !e.checkVisibility()) node.unseen = true;
    if (e.matches(SPEAKS) || said.has(e.id)) {
      const t = e.matches('option,button,[role=option],[role=button]') || said.has(e.id) ? clean(e.textContent) : own(e) || clean(e.textContent);
      if (t) node.text = safe(t, 300);
    }
    const kids = [...e.children].map(walk).filter(Boolean);
    // A plain box around one thing says nothing: it is left out, so a new wrapper is no change.
    if (kids.length) node.kids = kids;
    return Object.keys(node).length === 1 && !kids.length ? null
      : Object.keys(node).length === 2 && kids.length === 1 ? kids[0] : node;
  };
  return {page: where(location.href), assets: [...new Set([...document.querySelectorAll('script[src],link[href]')]
    .map(e => host(e.src || e.href)).filter(Boolean))].sort(), tree: walk(document.body)};
}"""


def structure(frame: Frame) -> dict:
    """The structure of one frame. Call it before anything is filled."""
    return {"schema": 1, **frame.evaluate(_TAKE)}


def holds_personal(shape: dict, personal: list[str]) -> bool:
    """Whether a value of the applicant stands in it. With no values to look for, it counts as holding one."""
    text = json.dumps(shape, ensure_ascii=False).casefold()
    digits = re.sub(r"\D", "", text)
    wanted = [value.strip().casefold() for value in personal if value and len(value.strip()) >= 5]
    return not wanted or any(
        value in text or (len(number := re.sub(r"\D", "", value)) >= 9 and number in digits) for value in wanted)


def save(shape: dict, portal: Path | str, page: int, personal: list[str]) -> Path | None:
    """``<portal>/<version>-<page>.json``: the same shape again keeps its file. None when nothing may be saved."""
    if holds_personal(shape, personal):
        return None
    portal = Path(portal)
    portal.mkdir(parents=True, exist_ok=True)
    text = json.dumps(shape, ensure_ascii=False, indent=1, sort_keys=True)
    versions = [(int(path.stem.split("-")[0]), path) for path in portal.glob(f"*-{page}.json")
                if path.stem.split("-")[0].isdigit()]
    for _, path in versions:
        if path.read_text(encoding="utf-8") == text:
            return path
    path = portal / f"{1 + max((number for number, _ in versions), default=0)}-{page}.json"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def portal_folder(site_type: str) -> str:
    """The folder name of a kind of site under ``structures/``."""
    return re.sub(r"[^a-z0-9.-]+", "-", site_type.casefold())


def _read_questions(path: Path) -> list[dict]:
    try:
        return list(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):  # none yet, or damaged: then none are known
        return []


def remember_questions(portal: Path | str, rows: list[dict]) -> None:
    """Keep ``{page, label, required, options, meaning}`` for a portal; the newest reading of a wording wins."""
    portal = Path(portal)
    portal.mkdir(parents=True, exist_ok=True)
    path = portal / "questions.json"
    kept = {(row["page"], row["label"]): row for row in _read_questions(path)}
    kept |= {(row["page"], row["label"]): row for row in rows}
    temporary = path.with_name("questions.tmp")
    temporary.write_text(json.dumps([kept[key] for key in sorted(kept)], ensure_ascii=False, indent=1),
                         encoding="utf-8", newline="\n")
    temporary.replace(path)


def known_questions(home: Path | str, url: str) -> list[dict]:
    """What the portal of this link asked before, page by page, from the private folder ``home``."""
    host = (urlsplit(url).hostname or "").lower()
    site = next((name for suffix, name in _SYSTEMS.items() if host == suffix or host.endswith("." + suffix)), host)
    return _read_questions(Path(home) / "structures" / portal_folder(site) / "questions.json")

