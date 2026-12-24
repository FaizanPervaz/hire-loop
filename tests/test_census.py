"""What the reader misses is counted by other code, and the run is never ready with it."""

from dataclasses import replace
from pathlib import Path

import pytest

from hireloop import census
from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.reader import read_fields

FIXTURES = Path(__file__).parent / "fixtures"
BOX = (FIXTURES / "role_box.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def test_the_role_checkbox_is_read_ticked_and_read_back(page):
    page.set_content(BOX)
    fields = {f.label: f for f in read_fields(page, "acme")}
    box = fields["I consent to the processing of my personal data for this application."]
    assert box.control == "checkbox" and box.required
    spec = [{"by": at.by, "value": at.value} for at in box.locators]
    controls = Controls(page)
    assert controls.read("checkbox", spec) is False
    controls.check(spec)
    assert controls.read("checkbox", spec) is True
    assert census.unlisted(page, fields.values()) == []


def test_a_box_the_reader_did_not_list_is_counted(page):
    page.set_content(BOX)
    fields = [f for f in read_fields(page, "acme") if f.control != "checkbox"]
    (missed,) = census.unlisted(page, fields)
    assert "I consent" in missed


@pytest.mark.parametrize("html,text", [
    ('<div><label>Role *</label><div role="combobox" tabindex="0" style="width:90px;height:20px">Pick</div></div>',
     "Role"),
    ('<div><label>Signature *</label><canvas width="90" height="30"></canvas></div>', "Signature"),
    ('<textarea aria-hidden="true" style="width:200px;height:50px"></textarea>', "textarea"),
])
def test_anything_fillable_or_marked_and_unlisted_is_counted(page, html, text):
    page.set_content(f"<form>{html}</form>")
    assert any(text in found for found in census.unlisted(page, []))


def test_a_stand_in_beside_a_listed_control_is_not_a_second_question(page):
    page.set_content((FIXTURES / "menu_dropdown.html").read_text(encoding="utf-8"))
    assert census.unlisted(page, read_fields(page, "tibber")) == []


@pytest.mark.parametrize("html,counted", [
    ('<header><div><button role="combobox" aria-label="Select language">English</button></div></header>', 0),
    ('<nav><button aria-haspopup="listbox">Deutsch</button></nav>', 0),
    ('<form><header><button role="combobox">English level</button></header></form>', 1),
    ('<div><button role="combobox">English level</button></div>', 1),
    ('<header><input type="text"></header>', 1),
])
def test_a_language_switcher_in_the_page_header_is_not_a_question(page, html, counted):
    from hireloop.census import unlisted

    page.set_content(html)
    assert len(unlisted(page.main_frame, [])) == counted


@pytest.mark.parametrize("html,counted", [
    ('<div><div><h3>Autofill from resume</h3><p>Upload your resume here to autofill key fields.</p>'
     '<input type="file"><button>Upload file</button></div></div>', 0),
    ('<div><p>Upload your resume</p><input type="file"></div>', 1),
    ('<div><p>Autofill from resume</p><input type="file" aria-labelledby="a"><input type="text" aria-labelledby="b">'
     '<span id="a">Portfolio</span><span id="b">Website</span></div>', 2),
])
def test_the_resume_autofill_box_is_never_a_question(page, html, counted):
    """Ashby: the box is never used, so it cannot be a question nobody read."""
    from hireloop.census import unlisted

    page.set_content(html)
    assert len(unlisted(page.main_frame, [])) == counted
