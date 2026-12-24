"""What a site puts into a box by itself is not an answer (ini-51r.43)."""

import json

import pytest

from hireloop import agent, profile
from hireloop.types import Job, Meaning
from tests.test_agent import page  # noqa: F401  (fixtures)

FORM = """<title>Job at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required
value="Somebody"><label for="z">Zorp town</label><input id="z" value="Lahore">
<label for="r">Zorp region*</label><input id="r" value="Punjab" required>
<label for="c">Zorp channel</label><select id="c"><option value="">Select...</option>
<option value="1" selected>Partner site</option></select>
<label><input type="checkbox" id="news" checked> Send me offers</label>
<button type="submit">Submit application</button></form>"""


def run(page, tmp_path, monkeypatch, body=FORM):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "answer_book": {}, "facts": {"first_name": "Robin", "phone": "+92 300 1234567"}}), encoding="utf-8")
    page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "runs",
                    profile_path=path)
    log = (tmp_path / "runs" / f"{end['run_id']}.jsonl").read_text(encoding="utf-8")
    return end, log


def test_ours_goes_in_the_rest_is_emptied_and_the_required_one_names_the_suggestion(page, tmp_path, monkeypatch):
    end, log = run(page, tmp_path, monkeypatch)
    assert page.locator("#first_name").input_value() == "Robin"
    assert page.locator("#z").input_value() == "" and page.locator("#r").input_value() == ""
    assert page.locator("#c").input_value() == "" and not page.locator("#news").is_checked()
    assert end["outcome"] == "needs_person" and "the site suggests: Punjab" in end["reason"]
    assert "The site had filled in Zorp town by itself; I took it out." in log
    assert not end["success"]["required_filled"]


def test_a_box_that_cannot_be_emptied_is_never_left_in_silently(page, tmp_path, monkeypatch):
    body = FORM.replace('<input id="z" value="Lahore">', '<input id="z" value="Lahore" '
                        'onchange="this.value=\'Lahore\'">')
    end, log = run(page, tmp_path, monkeypatch, body)
    assert "could not empty it" in log and end["outcome"] != "ready"


@pytest.mark.parametrize("phone, home, expected", [
    ("+92 300 1234567", "PK", "Pakistan (+92)"), ("+1 415 555 0132", "US", "United States (+1)"),
    ("+1 415 555 0132", "", None),
    # A number without a code goes by the country the person lives in; without one nothing is chosen.
    ("0300 1234567", "PK", "Pakistan (+92)"), ("0300 1234567", "", None), ("+1 415 555 0132", "PK", None),
])
def test_the_phone_country_fits_the_persons_number(tmp_path, phone, home, expected):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "answer_book": {}, "facts": {"phone": phone, "country_of_residence": home}}),
                    encoding="utf-8")
    options = ("Pakistan (+92)", "Canada (+1)", "United States (+1)")
    found = profile.load(path).answer(Meaning("phone_country"), Job("u", "g", "c", "1", "US", "C"), "Country", options)
    assert getattr(found, "text", None) == expected


SUBMIT = "<button type='submit'>Submit application</button></form>"
NAME = "<title>Job at Acme</title><form><label for='first_name'>First Name*</label><input id='first_name' required>"


def test_a_tick_the_page_keeps_by_click_is_really_taken_out(page, tmp_path, monkeypatch):
    """A React form keeps its own state and hears only the click."""
    body = (NAME + "<label><input type='checkbox' id='news' checked> Send me offers</label>" + SUBMIT
            + "<script>window.state = true; news.addEventListener('click', () => state = news.checked)</script>")
    run(page, tmp_path, monkeypatch, body)
    assert page.evaluate("state") is False


def test_a_default_radio_choice_is_put_to_the_person(page, tmp_path, monkeypatch):
    body = (NAME + "<fieldset><legend>Zorp channel</legend><label><input type='radio' name='z' checked> Partner"
            "</label><label><input type='radio' name='z'> Other</label></fieldset>" + SUBMIT)
    end, log = run(page, tmp_path, monkeypatch, body)
    assert end["outcome"] != "ready" and "could not empty it; the site suggests: Partner" in log


def test_a_box_the_site_fills_later_is_emptied_again(page, tmp_path, monkeypatch):
    body = ("<title>Job at Acme</title><form><label for='z'>Zorp town</label><input id='z'>"
            "<label for='first_name'>First Name*</label><input id='first_name' required>" + SUBMIT
            + "<script>first_name.addEventListener('change', () => z.value = 'Lahore')</script>")
    end, log = run(page, tmp_path, monkeypatch, body)
    assert page.locator("#z").input_value() == "" and "filled in Zorp town later" in log


def test_a_box_that_cannot_be_checked_is_not_called_empty(page, tmp_path, monkeypatch):
    def broken(self, *args):
        raise RuntimeError("no")

    monkeypatch.setattr(agent.Controls, "held", broken)
    end, log = run(page, tmp_path, monkeypatch)
    assert end["outcome"] != "ready" and "box not checked: zorp town: RuntimeError" in log


@pytest.mark.parametrize("guess, kept", [("United States +1", ""), ("Pakistan +92", "Pakistan +92")])
def test_the_country_code_the_page_sets_from_the_number_stays(page, tmp_path, monkeypatch, guess, kept):
    """The page follows the typed number: its choice stays when it fits the number, and only then."""
    body = ("<title>Job at Acme</title><form><label for='c'>Zorp code</label><select id='c'><option value=''>Select"
            f"</option><option>{guess}</option></select><label for='first_name'>First Name*</label>"
            "<input id='first_name' required>" + SUBMIT
            + f"<script>first_name.addEventListener('change', () => c.value = '{guess}')</script>")
    run(page, tmp_path, monkeypatch, body)
    assert page.locator("#c").input_value() == kept


def test_a_typed_number_without_its_country_code_is_not_ready(page, tmp_path, monkeypatch):
    """The box is optional on the page, but without it the number is wrong."""
    body = ("<title>Job at Acme</title><form><label for='c'>Zorp code</label><select id='c'><option value=''>Select"
            "</option><option selected>United States +1</option><option>Canada +1</option></select>"
            "<label for='first_name'>First Name*</label><input id='first_name' required>"
            "<label for='phone'>Phone*</label><input id='phone' type='tel' required>" + SUBMIT)
    end, log = run(page, tmp_path, monkeypatch, body)
    assert page.locator("#c").input_value() == "" and page.locator("#phone").input_value() == "+92 300 1234567"
    assert end["outcome"] == "needs_person" and "country code" in end["reason"] and "Zorp code" in end["reason"]
    assert not end["success"]["required_filled"]


# arch B1 and B2 (read of the release candidate).
FAR = '<label for="ref2">How far is your home from us?</label><input id="ref2">'
LATE = """<script>document.getElementById("first_name").addEventListener("input", () => { if (!window.t)
window.t = setTimeout(() => setInterval(() => { const e = document.getElementById("ref2");
if (!e.value) e.value = "12 km" }, 20), 1500) })</script>"""


@pytest.mark.parametrize("lock", ["readonly", 'aria-readonly="true"'])
def test_a_box_a_person_cannot_change_is_never_emptied(page, tmp_path, monkeypatch, lock):
    end, _ = run(page, tmp_path, monkeypatch, NAME + f'<label for="pos">Position</label><input id="pos" value="Engineer (REQ-77)" {lock}>' + SUBMIT)
    assert page.locator("#pos").input_value() == "Engineer (REQ-77)" and end["outcome"] == "ready", end["reason"]


def test_a_guess_seen_at_the_last_look_and_still_there_is_not_ready(page, tmp_path, monkeypatch):
    end, _ = run(page, tmp_path, monkeypatch, NAME + FAR + SUBMIT + LATE)
    assert page.locator("#ref2").input_value() == "12 km"  # the page puts it back at once
    assert end["outcome"] == "needs_person"


@pytest.mark.parametrize("label, value", [("When can you start?*", "2026-12-24"), ("Country of residence*", "Germany"),
                                          ("How many years of experience do you have?*", "0")])
def test_a_locked_box_with_a_question_to_the_person_is_shown_to_them(page, tmp_path, monkeypatch, label, value):
    box = f'<label for="q">{label}</label><input id="q" value="{value}" readonly required>'
    end, log = run(page, tmp_path, monkeypatch, NAME + box + SUBMIT)
    assert page.locator("#q").input_value() == value and end["outcome"] == "needs_person", end["outcome"]
    assert f"the site suggests: {value}" in log


@pytest.mark.parametrize("number, home, right", [("+61 412 345 678", "AU", "Australia +61"),
                                                 ("+39 312 345 6789", "IT", "Italy +39"),
                                                 ("+44 7700 900123", "GB", "United Kingdom +44"),
                                                 ("+1 415 555 0132", "US", "United States (+1)")])
def test_a_code_several_countries_share_goes_by_the_persons_own(tmp_path, number, home, right):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "answer_book": {}, "facts": {"phone": number, "country_of_residence": home}}),
                    encoding="utf-8")
    offered = ("Australia +61", "Christmas Island +61", "Italy +39", "Vatican City +39", "United Kingdom +44",
               "Guernsey +44", "United States (+1)", "Canada (+1)")
    found = profile.load(path)._dial_code(offered)
    assert found is not None and found.text == right
