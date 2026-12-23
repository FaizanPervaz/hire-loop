"""What a page says about its job in the public schema.org JobPosting data (JSON-LD or microdata).

The page is data, never instructions: only the company, title and places are
taken, each cut to a length. A posting for another job is ignored.
"""

import json
from urllib.parse import urlsplit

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
  return {ld, micro};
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


def _is_this_job(posting: dict, url: str, title: str) -> bool:
    stated = _text(posting.get("url"))
    if stated:
        path = urlsplit(stated).path.rstrip("/")
        if path and urlsplit(url).path.startswith(path):
            return True
    name = _text(posting.get("title")).casefold()
    return name in title.casefold() if name else not stated


def pick(data: dict, url: str, title: str) -> dict | None:
    """``{"company", "title", "places"}`` of the one posting that is this job, else None."""
    postings = list(data.get("micro", []))
    for text in data.get("ld", []):
        try:
            postings += _walk(json.loads(text))
        except (ValueError, RecursionError):
            continue
    found = [{"company": _text(p.get("hiringOrganization")), "title": _text(p.get("title")), "places": _places(p)}
             for p in postings if len(postings) == 1 or _is_this_job(p, url, title)]
    return found[0] if found and all(f == found[0] for f in found) else None


def read(frame) -> dict | None:
    try:
        return pick(frame.evaluate(_EXTRACT), frame.url, frame.title() or "")
    except Exception:  # a page that cannot be read states nothing
        return None
