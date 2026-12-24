"""The city by itself on a Lever-like box (ini-51r.46): suggestions under the box, and on leaving it the box is
rewritten to the chosen suggestion, or to the site's guess when nothing was chosen."""

import json

import pytest

from hireloop import agent, summary
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_cv_box import ROOT

PAGE = """<title>Engineer at Acme</title><form><label for="first_name">First Name*</label>
<input id="first_name" required><label for="location">Current location*</label><input id="location" required>
<div id="found"></div><button type="submit">Submit application</button></form><script>
const box = document.getElementById('location'), found = document.getElementById('found');
const all = ['Karachi, Sindh, Pakistan', 'Karachi Lines, Punjab, India', 'San Francisco, CA, USA'];
let picked = '';
box.addEventListener('input', () => { found.innerHTML = ''; const t = box.value.toLowerCase(); picked = '';
  for (const x of all.filter(v => t && v.toLowerCase().startsWith(t))) { const d = document.createElement('div');
    d.className = 'dropdown-location'; d.textContent = x;
    d.onmousedown = () => { picked = x; box.value = x; found.innerHTML = ''; }; found.append(d); } });
box.addEventListener('blur', () => setTimeout(() => { if (box.value && !picked) box.value = 'San Francisco, CA, USA';
  found.innerHTML = ''; }, 150));</script>"""


@pytest.mark.parametrize("facts", [{"city": "Karachi", "current_location": ""},
                                   {"current_location": "Karachi, Pakistan"}], ids=["city", "city and country"])
def test_the_city_is_chosen_and_stays(tmp_path, facts):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"country_of_residence": "PK", "state": "Sindh", "phone": "+92 300 0000000"} | facts
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=tmp_path / "p.json", no_ai=True)
        held = page.input_value("#location")
    lines = read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0]
    text = "\n".join(summary.lines([x for x in lines if x["event"] == "step"]))
    assert held == "Karachi, Sindh, Pakistan" and end["outcome"] == "ready", (held, end["reason"], text)
