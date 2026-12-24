"""Dropdowns made of buttons are read and operated; a marked question with nothing to operate is never skipped."""

from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls, SubmitRefused
from hireloop.reader import read_fields

PAGE = (Path(__file__).parent / "fixtures" / "button_lists.html").read_text(encoding="utf-8")


@pytest.fixture
def page():
    with open_page() as opened:
        opened.set_content(PAGE)
        yield opened


def fields(page):
    return {f.label.split(" *")[0]: f for f in read_fields(page, "acme")}


def spec(field):
    return [{"by": at.by, "value": at.value} for at in field.locators]


def test_buttons_that_open_a_list_are_read_and_the_unreadable_is_said(page):
    found = fields(page)
    assert set(found) == {"How did you hear about us?", "Office", "Your signature", "Send it"}
    assert {n: f.control for n, f in found.items()} == {"How did you hear about us?": "combobox", "Office": "combobox",
                                                        "Your signature": "unsupported", "Send it": "combobox"}
    assert all(f.required for f in found.values())


@pytest.mark.parametrize("name,options,pick", [
    ("How did you hear about us?", ["A friend", "LinkedIn"], "LinkedIn"),
    ("Office", ["Berlin", "Madrid"], "Madrid"),
])
def test_its_options_are_listed_picked_and_read_back(page, name, options, pick):
    field, controls = fields(page)[name], Controls(page, timeout_ms=2000)
    assert controls.read("combobox", spec(field)) == "", "the placeholder is not a value"
    assert controls.list_options(spec(field)) == options
    assert controls.open_then_pick(spec(field), pick) == pick
    assert controls.read("combobox", spec(field)) == pick


def test_a_button_that_could_send_the_form_is_not_clicked(page):
    with pytest.raises(SubmitRefused):
        Controls(page).list_options(spec(fields(page)["Send it"]))
