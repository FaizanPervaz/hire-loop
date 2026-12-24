"""The choices of a country box decide, not how it was read (ini-51r.43 G3): both readings, and a stored code."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).parent.parent
CODES = ["United States +1", "Canada +1", "Pakistan +92", "India +91"]
NAMES = ["United States", "Canada", "Pakistan", "India"]


def once(tmp_path, monkeypatch, options, guess, says, **facts):
    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": says, "country": None, "when": None, "polarity": None,
                                                      "employer": None}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"phone": "+92 300 0000000", "country_of_residence": "PK", "phone_country": "PK"} | facts
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    items = "".join(f"<option{' selected' if o == guess else ''}>{o}</option>" for o in options)
    html = ('<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" '
            f'required><label for="c">Country*</label><select id="c" required><option value="">Select</option>{items}'
            "</select><button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=tmp_path / "p.json")
        held = page.evaluate("() => { const e = document.getElementById('c'); return e.options[e.selectedIndex].text; }")
    return end, held


@pytest.mark.parametrize("says", ["phone_country", "country_of_residence", "unknown"])
@pytest.mark.parametrize("number", ["+92 300 0000000", "0092 300 0000000", "0300 0000000"],
                         ids=["plus", "00", "national"])
def test_a_list_with_codes_takes_the_country_of_the_number(tmp_path, monkeypatch, says, number):
    end, held = once(tmp_path, monkeypatch, CODES, "United States +1", says, phone=number)
    assert held == "Pakistan +92" and end["outcome"] == "ready", (held, end["reason"])


@pytest.mark.parametrize("says", ["phone_country", "country_of_residence"])
def test_a_list_of_names_takes_the_country_one_lives_in(tmp_path, monkeypatch, says):
    end, held = once(tmp_path, monkeypatch, NAMES, "United States", says)
    assert held == "Pakistan" and end["outcome"] == "ready", (held, end["reason"])


def test_a_code_several_countries_share_takes_home_and_never_the_first(tmp_path, monkeypatch):
    end, held = once(tmp_path, monkeypatch, CODES, "", "phone_country", phone="+1 415 555 0132",
                     country_of_residence="CA", phone_country="")
    assert held == "Canada +1", (held, end["reason"])
    end, held = once(tmp_path, monkeypatch, CODES, "United States +1", "phone_country", phone="+1 415 555 0132",
                     country_of_residence="PK", phone_country="")
    # Nothing of ours is chosen and the box is named. The site's own "+1" fits the number, so it is not taken out.
    assert held == "United States +1" and end["outcome"] != "ready" and "Country" in end["reason"], (held, end["reason"])


def test_a_number_no_choice_fits_leaves_no_guess_of_the_site(tmp_path, monkeypatch):
    end, held = once(tmp_path, monkeypatch, CODES, "United States +1", "phone_country", phone="+44 20 7946 0000")
    assert held == "Select" and end["outcome"] != "ready", (held, end["reason"])
