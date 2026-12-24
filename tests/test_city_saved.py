"""An old saved text does not decide a place box (ini-51r.46, qa2 on G6): the newest card answer, else the
details; the city goes in alone and region and country choose the line."""

import json

import pytest

from hireloop import agent
from hireloop.browser import open_page
from tests.test_cv_box import ROOT

LINES = ["Karachi, Sindh, Pakistan", "Karachi Lines, Punjab, India", "Lahore, Punjab, Pakistan"]
RECORD = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",'
          '"title":"Engineer","hiringOrganization":{"@type":"Organization","name":"Acme"}}</script>')
# A search that knows city names only: it offers nothing for "City, Country".
PAGE = RECORD + """<title>Engineer at Acme</title><form><label for="first_name">First Name*</label>
<input id="first_name" required><label for="c">Location (City)*</label>
<input id="c" role="combobox" aria-controls="l" required><ul id="l" role="listbox"></ul>
<button type="submit">Submit application</button></form><script>
const box = document.getElementById("c"), l = document.getElementById("l"), all = %s;
box.addEventListener("input", () => { l.innerHTML = ""; const t = box.value.toLowerCase();
  if (t && !t.includes(",")) for (const x of all.filter(v => v.toLowerCase().startsWith(t))) {
    const li = document.createElement("li"); li.setAttribute("role", "option"); li.textContent = x;
    li.onmousedown = () => { box.value = x; l.innerHTML = ""; }; l.append(li); } });</script>""" % json.dumps(LINES)


def visits(tmp_path, saved, card=None, city="Karachi", times=3):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"country_of_residence": "PK", "city": city, "state": "", "current_location": "",
                      "phone": "+92 300 0000000"}
    data["answer_book"] = {"location city|127.0.0.1|acme": saved}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    held = []
    for visit in range(1, times + 1):
        lent = {"answer_book": {"location city|*run": card}, "agreed": {}} if card else None
        with open_page() as page:
            page.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/apply?v={visit}", cache_dir=tmp_path / "c",
                            runs_dir=tmp_path / "r", profile_path=tmp_path / "p.json", no_ai=True,
                            **({"lent": lent} if lent else {}))
            held.append((page.input_value("#c"), end["outcome"]))
    return held


def test_an_old_saved_city_and_country_does_not_keep_the_box_empty(tmp_path):
    held = visits(tmp_path, "Karachi, Pakistan")
    assert held == [("Karachi, Sindh, Pakistan", "ready")] * 3, held


def test_a_newer_card_answer_wins_over_an_older_saved_one(tmp_path):
    held = visits(tmp_path, "Lahore, Pakistan", card="Karachi", city="Lahore", times=2)
    assert held == [("Karachi, Sindh, Pakistan", "ready")] * 2, held
