"""A switch, an editable text box and an input inside an open shadow root: read, filled and read back."""

import pytest

from hireloop import census
from hireloop.browser import open_page
from hireloop.controls import Controls, SubmitRefused
from hireloop.reader import read_fields

PAGE = """<form><p>* required</p>
<p id="fl">Open to travel? *</p>
<button type="button" role="switch" aria-checked="false" aria-labelledby="fl" id="sw">off</button>
<div id="gl">Why us? *</div>
<div role="textbox" contenteditable="true" aria-labelledby="gl" aria-required="true" style="border:1px solid;min-height:2em"></div>
<div id="host"></div>
<button type="submit">Submit application</button></form>
<script>
  const sw = document.getElementById('sw');
  sw.addEventListener('click', () => sw.setAttribute('aria-checked', sw.getAttribute('aria-checked') !== 'true'));
  document.getElementById('host').attachShadow({mode: 'open'}).innerHTML =
      '<label for="s">Nickname *</label><input id="s" required>';
</script>"""


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        opened.set_content(PAGE)
        yield opened


def test_each_is_read_with_its_question_and_operated(page):
    found = {f.label.rstrip(" *"): f for f in read_fields(page, "acme")}
    assert {name: f.control for name, f in found.items()} == {
        "Open to travel?": "checkbox", "Why us?": "textarea", "Nickname": "text"}
    assert all(f.required for f in found.values())
    spec = {name: [{"by": at.by, "value": at.value} for at in f.locators] for name, f in found.items()}
    controls = Controls(page)
    assert controls.read("checkbox", spec["Open to travel?"]) is False
    controls.check(spec["Open to travel?"])
    assert controls.read("checkbox", spec["Open to travel?"]) is True
    for name, value, control in (("Why us?", "Because.", "textarea"), ("Nickname", "Jo", "text")):
        assert controls.read(control, spec[name]) == ""
        controls.set_value(spec[name], value)
        assert controls.read(control, spec[name]) == value
    assert census.unlisted(page, found.values()) == []


def test_a_switch_that_could_send_the_form_is_not_pressed(page):
    fresh = page.context.browser.new_page()
    fresh.set_content('<form><button role="switch" aria-checked="false" aria-label="Send me on">x</button></form>')
    (field,) = read_fields(fresh, "acme")
    with pytest.raises(SubmitRefused):
        Controls(fresh).check([{"by": at.by, "value": at.value} for at in field.locators])
    fresh.close()
