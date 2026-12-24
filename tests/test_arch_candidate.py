"""arch, read of the candidate as for a real person (2b0f01f)."""

import dataclasses
import json

import pytest

from hireloop import agent, limits, profile
from hireloop.browser import open_page
from hireloop.types import Meaning

FORM = """<title>Engineer at Acme</title><form><label for="first_name">First Name*</label>
<input id="first_name" required>{more}<button type="submit">Submit application</button></form>"""
FAR = '<label for="ref2">How far is your home from us?</label><input id="ref2">'
LATE = """<script>document.getElementById("first_name").addEventListener("input", () => { if (!window.t)
window.t = setTimeout(() => setInterval(() => { const e = document.getElementById("ref2");
if (!e.value) e.value = "12 km" }, 20), 1500) })</script>"""


def fill(monkeypatch, tmp_path, more):
    def unknown(**call):
        nothing = dict.fromkeys(("country", "when", "polarity", "employer"))
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown", **nothing}, "options": {}}
                            for q in json.loads(call["prompt"])["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", unknown)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM.format(more=more), content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path="profiles/test.json")
        return end, page.evaluate("Object.fromEntries([...document.querySelectorAll('input')].map(e => [e.id, e.value]))")


@pytest.mark.parametrize("lock", ["readonly", 'aria-readonly="true"'])
def test_a_box_a_person_cannot_change_is_never_emptied(monkeypatch, tmp_path, lock):
    end, held = fill(monkeypatch, tmp_path, f'<label for="pos">Position</label><input id="pos" value="Engineer (REQ-77)" {lock}>')
    assert held["pos"] == "Engineer (REQ-77)" and end["outcome"] == "ready", end["reason"]


def test_a_guess_seen_at_the_last_look_and_still_there_is_not_ready(monkeypatch, tmp_path):
    end, held = fill(monkeypatch, tmp_path, FAR + LATE)
    assert held["ref2"] == "12 km"  # the page puts it back at once
    assert end["outcome"] == "needs_person"


@pytest.mark.parametrize("question", [
    "Are you authorized to work in the US until mid-2027?", "Are you authorized to work through FY-2027?",
    "Are you authorized to work in the US on an E-3?", "Do you hold an H-1B?"])
@pytest.mark.parametrize("name", ["work_authorized", "authorized_without_sponsorship"])
def test_a_permission_beside_any_digit_is_asked(name, question):
    assert limits.judge(Meaning(name, polarity="positive"), question, "yes", {}, "") is None


def test_needing_sponsorship_may_name_a_visa():
    said = "Will you now, or in the future, require sponsorship (i.e. H-1B visa, etc.)?"
    assert limits.judge(Meaning("needs_sponsorship", polarity="positive"), said, "yes", {}, "") == "yes"


@pytest.mark.parametrize("number, home, right", [("+61 412 345 678", "AU", "Australia +61"), ("+39 312 345 6789", "IT", "Italy +39"),
                                                 ("+44 7700 900123", "GB", "United Kingdom +44")])
def test_a_code_several_countries_share_goes_by_the_persons_own(number, home, right):
    person = profile.load("profiles/test.json")
    person = dataclasses.replace(person, facts=person.facts | {"phone": number, "country_of_residence": home})
    offered = ("Australia +61", "Christmas Island +61", "Italy +39", "Vatican City +39", "United Kingdom +44", "Guernsey +44")
    found = person._dial_code(offered)
    assert found is not None and found.text == right
