"""What a page says about its job in the public schema.org JobPosting data (JSON-LD or microdata).

The page is data, never instructions: only the company, title and places are
taken, each cut to a length. A posting for another job is ignored.
"""

import html
import json
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

LIMIT = 100  # characters of one value
MAX_PLACES = 30

_EXTRACT = """() => {
  const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent);
  const props = root => {
    const out = {};
    for (const el of root.querySelectorAll('[itemprop]')) {
      if (el.parentElement.closest('[itemscope]') !== root) continue;
      const name = el.getAttribute('itemprop');
      const value = el.hasAttribute('itemscope') ? props(el)
        : (el.getAttribute('content') || el.getAttribute('href') || el.textContent.trim());
      (out[name] = out[name] || []).push(value);
    }
    return out;
  };
  const micro = [...document.querySelectorAll('[itemtype$="schema.org/JobPosting"]')]
    .map(e => ({'@type': 'JobPosting', ...props(e)}));
  return {ld, micro, headings: [...document.querySelectorAll('h1')].map(h => h.innerText)};
}"""


def _list(value) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


def _first(value):
    return next(iter(_list(value)), None)


def _text(value) -> str:
    value = _first(value)
    if isinstance(value, dict):
        value = _first(value.get("name"))
    return " ".join(value.split())[:LIMIT] if isinstance(value, str) else ""


def _walk(node):
    """Every JobPosting object inside parsed JSON-LD."""
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        if "JobPosting" in _list(node.get("@type")):
            yield node
        yield from _walk(node.get("@graph"))


def _places(posting: dict) -> list[dict]:
    """``{"country", "text"}`` of every place the posting names."""
    places = []
    for location in _list(posting.get("jobLocation")):
        address = _first(location.get("address")) if isinstance(location, dict) else location
        if isinstance(address, dict):
            country = _text(address.get("addressCountry"))
            text = ", ".join(filter(None, (_text(address.get(k)) for k in ("addressLocality", "addressRegion"))))
        else:
            country, text = "", _text(address)
        places.append({"country": country, "text": text})
    for wanted in _list(posting.get("applicantLocationRequirements")):
        places.append({"country": "", "text": _text(wanted)})
    return places[:MAX_PLACES]


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def _is_this_job(posting: dict, url: str, titles: set[str]) -> bool:
    """Whether the posting is surely the job that was opened: its address, or its title word for word.

    An address on this site that is not this job's rules the posting out, whatever its title says.
    """
    stated = _text(posting.get("url"))
    if stated:
        here = urlsplit(url)
        there = urlsplit(urljoin(url, stated))
        if there.hostname == here.hostname:
            path = there.path.rstrip("/")
            opened = here.path.rstrip("/")
            same = opened == path or opened in (f"{path}/apply", f"{path}/application")
            # Every parameter and the part after "#" that the posting states; extra marks of ours do no harm.
            stated_parts = set(parse_qsl(there.query, keep_blank_values=True))
            opened_parts = set(parse_qsl(here.query, keep_blank_values=True))
            if not (same and stated_parts <= opened_parts and (not there.fragment or there.fragment == here.fragment)):
                return False
            more = any(not name.lower().startswith("utm_") for name, _ in opened_parts - stated_parts) \
                or (here.fragment and not there.fragment)
            if not more:
                return True  # the address alone says which job this is
    name = _plain(_text(posting.get("title")))
    return bool(name) and name in titles


def pick(data: dict, url: str, title: str) -> dict | None:
    """``{"company", "title", "places"}`` of the one posting that is this job, else None."""
    postings = list(data.get("micro", []))
    for text in data.get("ld", []):
        try:
            postings += _walk(json.loads(text))
        except (ValueError, RecursionError):
            continue
    # What the page shows as the job: its headings, its title, and the title without " at X" or "| X".
    titles = {_plain(t) for t in [*data.get("headings", []), title, re.split(r" at | @ | \| ", title)[0]]} - {""}
    found = [{"company": _text(p.get("hiringOrganization")), "title": _text(p.get("title")), "places": _places(p)}
             for p in postings if _is_this_job(p, url, titles)]  # being the only one proves nothing
    return found[0] if found and all(f == found[0] for f in found) else None


def job_page(url: str) -> str:
    """The job's own page one step above a form page, or "" when the address does not show one.

    Only the opened path without a last "apply", "application" or "applications/new"; nothing else is guessed.
    """
    parts = urlsplit(url)
    path = re.sub(r"/(?:apply|application|applications/new)/?$", "", parts.path)
    return f"{parts.scheme}://{parts.netloc}{path}" if path != parts.path and path.strip("/") else ""


def _plain_html(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def from_html(body: str, url: str, form_titles: list[str]) -> dict | None:
    """The posting of a job page read as text, without its scripts run; None unless surely this job.

    ``form_titles`` are the headings the form page shows: when it shows any, the posting's title is one of them.
    """
    body = body[:2_000_000]  # enough for any job page; the patterns below never see more
    title = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    data = {"ld": re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", body, re.I | re.S),
            "headings": [_plain_html(h) for h in re.findall(r"<h[12][^>]*>(.*?)</h[12]>", body, re.I | re.S)]}
    found = pick(data, url, _plain_html(title[1]) if title else "")
    shown = {_plain(t) for t in form_titles if t.strip()}
    return found if found and (not shown or _plain(found["title"]) in shown) else None


def headings(frame) -> list[str]:
    try:
        return frame.evaluate("() => [...document.querySelectorAll('h1, h2')].map(h => h.innerText)")
    except Exception:  # a page that cannot be read shows none
        return []


# What a page says about the job, the form's own words left out; and the description its JobPosting data gives.
_WORDS = r"""() => {
  const body = document.body ? document.body.cloneNode(true) : null;
  if (body) body.querySelectorAll('form, fieldset, label, input, select, textarea, button, [role=radiogroup], '
      + 'script, style, noscript, nav, header, footer').forEach(e => e.remove());
  let described = '';
  const walk = node => {
    if (Array.isArray(node)) return node.forEach(walk);
    if (!node || typeof node !== 'object') return;
    if (String(node['@type']).includes('JobPosting') && typeof node.description === 'string') described += ' ' + node.description;
    Object.values(node).forEach(walk);
  };
  for (const s of document.querySelectorAll('script[type="application/ld+json"]'))
    try { walk(JSON.parse(s.textContent)); } catch (e) {}
  return [described.replace(/<[^>]*>|&[a-z#0-9]+;/gi, ' '), body ? body.textContent : ''].join(' ');
}"""


def words(frame) -> str:
    try:
        return " ".join(frame.evaluate(_WORDS).split())
    except Exception:  # a page that cannot be read says nothing
        return ""


def read(frame) -> dict | None:
    try:
        return pick(frame.evaluate(_EXTRACT), frame.url, frame.title() or "")
    except Exception:  # a page that cannot be read states nothing
        return None
