"""Lever-style cards, on a local page: the question is the card's own label, never an option."""

from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.reader import read_fields

PAGE = (Path(__file__).parent / "fixtures" / "lever.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        opened.set_content(PAGE)
        yield opened


@pytest.fixture(scope="module")
def fields(page):
    return {f.locators[1 if f.locators[0].by == "id" else 0].value: f for f in read_fields(page, "nium")}


@pytest.mark.parametrize("name,label", [
    ("resume", "Resume/CV✱"),
    ("location", "Current location✱"),
    ("cards[a1][field0]", "Do you have the legal right to work in the country this role is based?✱"),
    ("cards[a1][field1]", "Do you live in the city where this role is based?✱"),
    ("cards[a1][field2]", "What are your compensation expectations for this role?✱"),
    ("cards[a1][field3]", "What's your availability to start a new position?✱"),
    ("eeo[gender]", "Gender"),
    ("eeo[veteran]", "Veteran status"),
])
def test_each_field_carries_the_cards_question(fields, name, label):
    assert fields[name].label == label
    assert fields[name].required == label.endswith("✱")


def test_two_yes_no_groups_are_two_different_questions(fields):
    first, second = fields["cards[a1][field0]"], fields["cards[a1][field1]"]
    assert first.control == second.control == "radio" and first.key != second.key
    assert [o.label for o in first.options] == ["Yes", "No, I require sponsorship/work permit"]


def test_every_radio_option_can_be_ticked_by_its_own_id(page, fields):
    ids = [o.dom_id for f in fields.values() if f.control == "radio" for o in f.options]
    assert len(ids) == len(set(ids)) == 6
    second = fields["cards[a1][field1]"].options[0]
    Controls(page).check([{"by": "id", "value": second.dom_id}])
    assert page.locator('[name="cards[a1][field1]"]').first.is_checked()
    assert not page.locator('[name="cards[a1][field0]"]').first.is_checked()


def test_a_lone_box_keeps_its_own_text_and_gets_the_card_label_as_help(fields):
    box = fields["consent[marketing]"]
    assert box.control == "checkbox"
    assert box.label == "Nium has my consent to contact me about future job opportunities."
    assert box.help == "Future opportunities"


def test_the_lever_submit_button_is_found_and_refused(page):
    from hireloop import agent
    from hireloop.controls import SubmitRefused

    controls = Controls(page, agent.SUBMIT["lever"])
    button = controls.find(agent.SUBMIT["lever"])
    assert button.inner_text() == "Submit application"
    with pytest.raises(SubmitRefused):
        controls.click(button)
