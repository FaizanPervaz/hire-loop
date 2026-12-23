"""Ashby's markup: unlinked labels, placeholder text, Yes/No button pairs (ini-51r.10, from attio's form)."""

import pytest

from hireloop import agent, meanings
from hireloop.browser import open_page
from hireloop.controls import Controls, SubmitRefused
from hireloop.reader import read_fields
from hireloop.types import Field, Option
from tests.test_agent import apply, page, serve  # noqa: F401  (fixtures)

PAGE = """<!doctype html><meta charset="utf-8"><title>Engineer at Acme</title>
<div><label class="_required_x" for="_name">Name</label><div><input id="_name" name="_name" required placeholder="Type here..."></div></div>
<div><label class="_required_x" for="_loc">Location</label><div><p>Your current home location</p></div>
  <div><input role="combobox" aria-expanded="false" placeholder="Start typing..."><button type="button"></button></div></div>
<div><label class="_required_x" for="y1">Have you worked in a SaaS company before?</label>
  <div class="_yesno_x"><button type="button" aria-pressed="false" data-option="yes">Yes</button><button type="button" aria-pressed="false" data-option="no">No</button></div></div>
<div><button>Upload File</button></div>
<button>Submit Application</button>
<script>for (const b of document.querySelectorAll('[data-option]')) b.onclick = () => {
  for (const other of b.parentElement.children) other.setAttribute('aria-pressed', String(other === b)); };</script>"""


@pytest.fixture
def fields(page):
    page.set_content(PAGE)
    return {f.label: f for f in read_fields(page, company="Acme")}


def test_the_wording_is_read_and_not_the_placeholder(fields):
    assert list(fields) == ["Name", "Location", "Have you worked in a SaaS company before?"]
    assert fields["Location"].control == "combobox" and fields["Location"].required
    assert fields["Location"].locators[0].by == "id"


def test_a_yes_no_button_pair_is_a_required_radio_that_can_be_set_and_read(page, fields):
    pair = fields["Have you worked in a SaaS company before?"]
    assert (pair.control, pair.required, [o.label for o in pair.options]) == ("radio", True, ["Yes", "No"])
    controls = Controls(page)
    no = [{"by": "id", "value": pair.options[1].dom_id}]
    assert controls.read("radio", no) is False
    controls.check(no)
    assert controls.read("radio", no) is True


def test_a_button_that_is_not_a_choice_is_not_ticked(page, fields):
    with pytest.raises(SubmitRefused):
        Controls(page).check([{"by": "css", "value": "button:has-text('Submit Application')"}])


@pytest.mark.parametrize("label", ["Select...", "Select one", "Type here...", "Start typing...", "Please select", "Choose"])
def test_a_placeholder_is_not_a_question(label):
    assert not meanings.is_question(Field(key="x", label=label, control="text", options=(Option("A"),)))


def test_the_submit_button_is_found_and_one_bad_control_does_not_end_the_run(page, monkeypatch, tmp_path):
    body = PAGE.replace('<input role="combobox" aria-expanded="false" placeholder="Start typing...">',
                        '<input role="combobox" aria-expanded="false" style="pointer-events:none">')
    serve(page, body)
    monkeypatch.setattr(agent.ai, "ask", lambda **kwargs: {"answers": []})
    monkeypatch.setattr(agent, "site_type_of", lambda address: "ashby")
    end = agent.run(page, "https://jobs.ashbyhq.com/acme/1", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path="profiles/test.json")
    assert end["success"]["submit_reached"] and end["outcome"] == "needs_person", end["reason"]
    assert "Location" in end["reason"] and page.locator("#_name").input_value()


def test_a_radio_group_headed_by_a_label_takes_its_question_and_required_from_it(page):
    page.set_content("""<fieldset><label class="_heading _required_x" for="group-1">Which role is yours?</label>
      <div><input type="radio" id="a" name="g"><label for="a">Lead</label></div>
      <div><input type="radio" id="b" name="g"><label for="b">Support</label></div></fieldset>""")
    (group,) = read_fields(page, company="Acme")
    assert (group.label, group.required, [o.label for o in group.options]) == ("Which role is yours?", True,
                                                                            ["Lead", "Support"])
