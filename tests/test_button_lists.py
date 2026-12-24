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


SKILLS = ('<form><div class="entry"><label class="q">Which have you used? *</label>'
          '<div><input type="checkbox" name="a1" id="a1"><label for="a1">Python</label></div>'
          '<div><input type="checkbox" name="a2" id="a2"><label for="a2">SQL</label></div>'
          '<div><input type="checkbox" name="a3" id="a3"><label for="a3">Go</label></div></div></form>')


def test_boxes_under_one_heading_are_one_question(page):
    page.set_content(SKILLS)
    found = read_fields(page, "acme")
    assert [(f.control, f.label, f.required) for f in found] == [("checkbox_group", "Which have you used? *", True)]
    assert [(o.label, o.dom_id) for o in found[0].options] == [("Python", "a1"), ("SQL", "a2"), ("Go", "a3")]


@pytest.mark.parametrize("html", [
    # consent sentences are each their own question, however they are laid out
    '<form><fieldset><legend>Agreements</legend><label><input type="checkbox" name="p">I have read the privacy '
    'notice and I agree to the processing of my personal data for this application.</label><label>'
    '<input type="checkbox" name="m">I would like to receive news, offers and messages about future openings at '
    'the company and its partners.</label></fieldset></form>',
    # no heading: nothing says they belong together
    '<form><div><label><input type="checkbox" name="x">One</label><label><input type="checkbox" name="y">Two'
    '</label></div></form>',
])
def test_boxes_that_are_not_one_question_stay_apart(page, html):
    page.set_content(html)
    assert [f.control for f in read_fields(page, "acme")] == ["checkbox", "checkbox"]


def test_a_menu_beside_a_hidden_proxy_input_is_a_dropdown(page):
    page.set_content((Path(__file__).parent / "fixtures" / "menu_dropdown.html").read_text(encoding="utf-8"))
    (field,) = read_fields(page, "tibber")
    assert field.control == "combobox" and field.required and field.label.startswith("How did you hear")
    controls, pick = Controls(page, timeout_ms=2000), "Social Media (LinkedIn, Facebook etc)"
    assert controls.read("combobox", spec(field)) == ""
    assert controls.list_options(spec(field)) == [
        "Referred by a friend or colleague", pick, "Tibber Website"]
    assert controls.open_then_pick(spec(field), pick) == pick
    assert controls.read("combobox", spec(field)) == pick, "the button's permanent words are not the value"
    assert controls.find([{"by": "css", "value": "button[type=submit], input[type=submit]"}]).count() == 1


def test_a_button_that_opens_a_dialog_is_not_a_second_question(page):
    # As on the real form: the picker's own hidden search box stands before the phone box.
    page.set_content('<form><div><label for="p">Phone*</label><div><div><button type="button" aria-haspopup="dialog" '
                     'aria-expanded="false" title="Sweden">+46</button><div hidden><input type="search"></div></div>'
                     '<input id="p" type="tel" required></div></div></form>')
    assert [(f.control, f.label) for f in read_fields(page, "acme")] == [("text", "Phone*")]


def test_a_picked_value_shown_inside_the_button_does_not_make_it_a_new_question(page):
    page.set_content((Path(__file__).parent / "fixtures" / "menu_dropdown.html").read_text(encoding="utf-8"))
    (before,) = read_fields(page, "tibber")
    Controls(page, timeout_ms=2000).open_then_pick(spec(before), "Tibber Website")
    (after,) = read_fields(page, "tibber")
    assert (after.key, after.label, after.control) == (before.key, before.label, "combobox")
