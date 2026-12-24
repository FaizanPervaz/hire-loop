"""Teamtailor's widgets, copied from the saved structure of one form (ini-51r.43)."""

import pytest

from hireloop import success
from hireloop.agent import ANY_SUBMIT
from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.reader import read_fields

PAGE = """<!doctype html><meta charset="utf-8"><form id="job-application-form" method="post">
<fieldset id="id_1"><legend id="id_1_label">How did you hear about Tibber?*Required</legend><div>
  <div><input required style="opacity:0;width:1px;height:1px;position:absolute" tabindex="-1">
    <button type="button" role="button" id="b" aria-required="true" aria-labelledby="id_1_label id_1_sel"
            aria-label="Select an option"><div id="id_1_sel">Select an option</div></button>
    <div id="dropdown" hidden><button type="button" role="menuitemradio">Referred by a friend</button>
      <button type="button" role="menuitemradio">Job Board</button></div></div></div></fieldset>
<div id="upload_resume_field"></div>
<input type="submit" value="Submit application"></form>
<script>
const open = document.getElementById('b'), list = document.getElementById('dropdown');
open.onclick = () => { list.hidden = !list.hidden; };
for (const item of list.children) item.onclick = () => {
  document.getElementById('id_1_sel').textContent = item.textContent;
  document.querySelector('fieldset input').value = item.textContent; list.hidden = true; };
</script>"""


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def test_how_did_you_hear_is_read_listed_and_picked(page):
    page.set_content(PAGE)
    found = [f for f in read_fields(page, company="Tibber") if f.label.startswith("How did you hear")]
    assert len(found) == 1 and found[0].required and found[0].control == "combobox"
    controls = Controls(page, timeout_ms=2000)
    at = [{"by": "id", "value": "b"}]
    assert controls.list_options(at) == ["Referred by a friend", "Job Board"]
    assert controls.open_then_pick(at, "Job Board") == "Job Board"
    assert page.locator("fieldset input").input_value() == "Job Board"


@pytest.mark.parametrize("extra,reached", [
    ('<button type="submit"><svg></svg></button>', True),  # an icon button added by the upload
    ('<button type="submit">Send another application</button>', False),  # two that read as sending
])
def test_the_final_button_is_the_one_that_reads_as_sending(page, extra, reached):
    page.set_content(PAGE.replace('<div id="upload_resume_field">', f'<div id="upload_resume_field">{extra}'))
    result = success.evaluate(Controls(page, ANY_SUBMIT, timeout_ms=1000), ANY_SUBMIT, [True], read=[])
    assert result["submit_reached"] is reached
