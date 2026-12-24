"""The generic form reader, on a local page with trap fields."""

from pathlib import Path

import pytest

from hireloop.browser import open_page
from hireloop.reader import read_fields

PAGE = (Path(__file__).parent / "fixtures" / "reader.html").read_text(encoding="utf-8")


fields_page: list = []


@pytest.fixture(scope="module")
def fields():
    with open_page() as page:
        fields_page.append(page)
        page.set_content(PAGE)
        page.wait_for_timeout(300)
        yield {f.label: f for f in read_fields(page, company="Acme")}


def test_exactly_the_visible_fields_are_returned_in_page_order(fields):
    assert list(fields) == ["First Name*", "About", "Email", "Size", "Country*", "Authorized?*",
                            "Which apply?", "I agree", "Resume/CV*", "City at Acme"]


@pytest.mark.parametrize("label,control,required", [
    ("First Name*", "text", True), ("About", "textarea", False), ("Email", "text", True),
    ("Size", "select", False), ("Country*", "combobox", True), ("Authorized?*", "radio", True),
    ("Which apply?", "checkbox_group", True), ("I agree", "checkbox", False), ("Resume/CV*", "file", True),
])
def test_control_and_required(fields, label, control, required):
    assert (fields[label].control, fields[label].required) == (control, required)


def test_options_and_their_completeness(fields):
    assert [o.label for o in fields["Size"].options] == ["Small", "Large"]
    assert [(o.label, o.dom_id) for o in fields["Authorized?*"].options] == [("Yes", "y"), ("No", "n")]
    assert fields["Country*"].options_complete is False


def test_key_locators_limits_and_frame(fields):
    assert fields["First Name*"].key == "first name"
    assert fields["City at Acme"].key == "city at {company}"
    assert fields["City at Acme"].frame == ("iframe#emb",)
    assert [loc.by for loc in fields["Email"].locators] == ["name", "label"]
    assert fields["About"].max_length == 200
    assert fields["Resume/CV*"].accept == ".pdf"
    assert fields["Size"].section == "About you"


def test_help_is_the_description_without_the_error_and_page_is_set(fields):
    assert fields["About"].help == "Keep it short."
    assert fields["First Name*"].help == ""
    assert fields["About"].page == {"index": 0, "id": None}


@pytest.fixture(scope="module")
def blank(fields):  # the module's browser is already open: a second one cannot start beside it
    yield fields_page[0]


def test_a_page_with_no_body_for_a_moment_is_read_again(blank):
    """Pinterest: the page was replacing itself, and "innerText of null" ended the run."""
    blank.set_content('<form><label for="n">Full name*</label><input id="n" required></form>')
    blank.evaluate("() => { const body = document.body; body.remove(); "
                  "setTimeout(() => document.documentElement.append(body), 700); }")
    assert [f.label for f in read_fields(blank, company="Acme")] == ["Full name*"]


def test_a_frame_that_never_has_a_body_holds_nothing_and_ends_nothing(blank):
    """Seen on one Greenhouse run in three: the retry met the same missing body."""
    blank.set_content('<form><label for="n">Full name*</label><input id="n" required></form>')
    blank.evaluate("() => document.body.remove()")
    assert read_fields(blank, company="Acme") == []
