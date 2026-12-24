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


RECORD = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",'
          '"title":"Engineer","hiringOrganization":{"@type":"Organization","name":"Acme"}}</script>')


@pytest.mark.parametrize("saved", ["PK", "Pakistan", "United States +1"])
@pytest.mark.parametrize("says", ["phone_country", "country_of_residence"])
def test_every_later_visit_decides_by_the_choices_whatever_was_saved(tmp_path, monkeypatch, says, saved):
    """qa1: visit 1 right, every later visit wrong, with "PK" saved as a card answer for Country."""
    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        if isinstance(sent, list):
            return {"a": [0] * len(sent)}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": says, "country": None, "when": None, "polarity": None,
                                                      "employer": None}, "options": {}} for q in sent["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"phone": "+92 300 0000000", "country_of_residence": "PK", "phone_country": "PK"}
    data["answer_book"] = {"country|127.0.0.1|acme": saved}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    items = "".join(f"<option{' selected' if o == 'United States +1' else ''}>{o}</option>" for o in CODES)
    html = (f'{RECORD}<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input '
            f'id="first_name" required><label for="c">Country*</label><select id="c" required><option value="">Select'
            f"</option>{items}</select><button>Submit application</button></form>")
    held = []
    for visit in (1, 2, 3):
        with open_page() as page:
            page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/apply?visit={visit}", cache_dir=tmp_path / "c",
                            runs_dir=tmp_path / "r", profile_path=tmp_path / "p.json")
            held.append((page.evaluate("() => { const e = document.getElementById('c'); "
                                       "return e.options[e.selectedIndex].text; }"), end["outcome"]))
    assert held == [("Pakistan +92", "ready")] * 3, held


@pytest.mark.parametrize("shape", ["{code} {name}", "({code}) {name}", "{name} {code}", "{name} ({code})"])
def test_the_code_first_or_last_and_a_wrong_saved_answer(tmp_path, monkeypatch, shape):
    """arch: code in front, reading unknown, a wrong saved answer: it ended wrong and ready."""
    pairs = [("+1", "United States"), ("+1", "Canada"), ("+92", "Pakistan"), ("+91", "India")]
    options = [shape.format(code=code, name=name) for code, name in pairs]
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    saved = {"country|127.0.0.1|acme": options[0]}

    def with_record(page, html):
        page.route("**/*", lambda route: route.fulfill(body=RECORD + html, content_type="text/html"))

    monkeypatch.setattr(agent.ai, "ask", lambda **k: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown", "country": None, "when": None, "polarity": None,
                                  "employer": None}, "options": {}} for q in json.loads(k["prompt"])["questions"]]})
    data["facts"] |= {"phone": "+92 300 0000000", "country_of_residence": "PK", "phone_country": "PK"}
    data["answer_book"] = saved
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    items = "".join(f"<option{' selected' if o == options[0] else ''}>{o}</option>" for o in options)
    html = ('<title>Engineer at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" '
            f'required><label for="c">Country*</label><select id="c" required><option value="">Select</option>{items}'
            "</select><button>Submit application</button></form>")
    with open_page() as page:
        with_record(page, html)
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path=tmp_path / "p.json")
        held = page.evaluate("() => { const e = document.getElementById('c'); return e.options[e.selectedIndex].text; }")
    assert held == options[2] and end["outcome"] == "ready", (held, end["reason"])


@pytest.mark.parametrize("line, shown, held", [
    ("Pakistan +92", "+92", True), ("+92 Pakistan", "+92", True), ("PK (+92)", "+92", True),
    ("+1 Canada", "+12", False), ("+92 Pakistan", "+9", False), ("India +91", "+92", False)])
def test_a_closed_box_that_shows_only_the_code_holds_its_line(line, shown, held):
    run = agent.Run.__new__(agent.Run)
    run.controls = type("C", (), {"read": lambda *a: shown})()
    run.spec, run.frame = (lambda field: []), []
    field = type("F", (), {"control": "combobox"})()
    assert run.read_back(field, agent.Answer(line, line), None, line)[0] is held
