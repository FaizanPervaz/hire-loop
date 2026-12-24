"""What the details already answer is filled (ini-51r.46, items 1, 2, 5), on local copies with invented details."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).parent.parent
FORM = ('<title>Engineer at Acme</title><form><label for="first_name">First Name*</label>'
        '<input id="first_name" required>{}<button>Submit application</button></form>')


def select(label, options, guess):
    items = "".join(f"<option{' selected' if o == guess else ''}>{o}</option>" for o in options)
    return f'<label for="c">{label}*</label><select id="c" required><option value="">Select</option>{items}</select>'


def person(tmp_path, **facts):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"phone": "+92 300 0000000", "country_of_residence": "PK", "city": "Lahore", "state": "Punjab",
                      "current_location": ""} | facts
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def go(tmp_path, monkeypatch, body, profile, says="unknown"):
    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": says, "country": None, "when": None, "polarity": None,
                                                      "employer": None}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM.format(body), content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=profile)
        held = page.evaluate("() => { const e = document.getElementById('c'); return e.tagName === 'SELECT'"
                             " ? e.options[e.selectedIndex].text : e.value; }")
    return end, held


@pytest.mark.parametrize("says", ["country_of_residence", "unknown", "phone_country"])
def test_the_phones_country_is_ours_and_not_the_sites_guess(tmp_path, monkeypatch, says):
    box = select("Country", ["United States +1", "Pakistan +92", "India +91"], "United States +1")
    end, held = go(tmp_path, monkeypatch, box, person(tmp_path), says)
    assert held == "Pakistan +92", end["reason"]


def test_a_named_country_is_found_for_a_stored_code(tmp_path, monkeypatch):
    box = select("Country", ["United States", "Pakistan", "India"], "United States")
    end, held = go(tmp_path, monkeypatch, box, person(tmp_path), "country_of_residence")
    assert held == "Pakistan", end["reason"]


def places(*offered):
    return ('<label for="c">Location (City)*</label><input id="c" role="combobox" aria-controls="l" required>'
            '<ul id="l" role="listbox"></ul><script>const box = document.getElementById("c"), l = '
            f'document.getElementById("l"), all = {json.dumps(offered)};'
            'box.addEventListener("input", () => { l.innerHTML = ""; const typed = box.value.toLowerCase();'
            ' if (typed) for (const t of all.filter(x => x.toLowerCase().startsWith(typed))) {'
            ' const li = document.createElement("li"); li.setAttribute("role", "option"); li.textContent = t;'
            ' li.onmousedown = () => { box.value = t; l.innerHTML = ""; }; l.append(li); } });</script>')


@pytest.mark.parametrize("facts", [{}, {"current_location": "Lahore, Pakistan"}], ids=["city only", "city and country"])
def test_the_city_is_picked_by_the_persons_own_country(tmp_path, monkeypatch, facts):
    box = places("Lahore, Virginia, United States", "Lahore, Punjab, Pakistan")
    end, held = go(tmp_path, monkeypatch, box, person(tmp_path, **facts))
    assert held == "Lahore, Punjab, Pakistan", end["reason"]


def test_two_places_that_fit_are_left_to_the_person(tmp_path, monkeypatch):
    box = places("Lahore, Sindh, Pakistan", "Lahore, Balochistan, Pakistan")
    end, held = go(tmp_path, monkeypatch, box, person(tmp_path, state=""))
    assert held in ("", "Lahore") and end["outcome"] != "ready", (held, end["reason"])


@pytest.mark.parametrize("label", ["What is your desired salary for this role?", "What is your expected salary?"])
def test_the_salary_question_is_answered_from_the_salary_details_without_ai(tmp_path, monkeypatch, label):
    salary = {"currency": "USD", "period": "year", "min": 150000, "max": 180000}
    box = f'<label for="c">{label}*</label><input id="c" required>'
    end, held = go(tmp_path, monkeypatch, box, person(tmp_path, salary_expectation=salary))
    assert held == "150,000 to 180,000 USD per year", end["reason"]  # arch: one line given, no place: that one (P3)
