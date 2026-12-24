"""Every ordinary sign of a required field is read; a field that cannot be placed is never called optional."""

import pytest

from hireloop.browser import open_page
from hireloop import census, success
from hireloop.reader import read_fields


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def read(page, html):
    page.set_content(f"<form>{html}</form>")
    return {f.label or f.locators[0].value: f for f in read_fields(page, "acme")}


MARKED = '<label for="m">Marked one</label><input id="m" required>'


@pytest.mark.parametrize("html", [
    '<label for="a">First name*Required</label><input id="a">',
    '<label for="a">First name (required)</label><input id="a">',
    '<label for="a">* First name</label><input id="a">',
    '<div><label for="a">First name</label><span>*</span><input id="a"></div>',
    '<div><label for="a">First name</label><input id="a"><small>Required</small></div>',
    '<div><label for="a" class="is-required">First name</label><input id="a"></div>',
    '<style>label.x::after { content: " *" }</style><label class="x" for="a">First name</label><input id="a">',
    '<fieldset><legend>Skills *</legend><label><input type="checkbox" name="s">One</label>'
    '<label><input type="checkbox" name="s">Two</label></fieldset>',
    '<div role="group" aria-required="true"><label><input type="checkbox" name="s">One</label>'
    '<label><input type="checkbox" name="s">Two</label></div>',
])
def test_an_ordinary_sign_makes_the_field_required(page, html):
    field = next(iter(read(page, html).values()))
    assert field.required and not field.unsure


def test_an_unmarked_labelled_field_on_a_page_that_marks_is_optional(page):
    fields = read(page, MARKED + '<div><label for="o">Website</label><input id="o"></div>')
    assert not fields["Website"].required and not fields["Website"].unsure


@pytest.mark.parametrize("note", ["", "<p>* indicates a required field</p>"])
def test_a_field_with_no_label_of_its_own_is_unknown_where_the_page_marks(page, note):
    marked = '<div><label for="m">Marked *</label><input id="m"></div>'
    fields = read(page, note + marked + '<div><input id="p" placeholder="Your city"></div>')
    assert fields["Your city"].required and fields["Your city"].unsure


def test_on_a_form_with_no_sign_at_all_nothing_is_called_optional(page):
    fields = read(page, '<label for="a">Name</label><input id="a"><label for="b">City</label><input id="b">')
    assert [(f.required, f.unsure) for f in fields.values()] == [(True, True), (True, True)]


@pytest.mark.parametrize("html", [
    '<fieldset><legend>Status</legend><label><input type="radio" name="s">Visa Required</label>'
    '<label><input type="radio" name="s">Not needed</label></fieldset>',
    '<label for="a">Please say what visa support is required</label><input id="a">',
])
def test_the_word_in_an_option_or_a_sentence_is_no_mark(page, html):
    page.set_content(f'<form><label for="m">Name *</label><input id="m">{html}</form>')
    assert [f.required for f in read_fields(page, "acme")][1:] == [False]
    assert success.unread_labels(page, ["Name *"]) == []
    assert not [found for found in census.unlisted(page, read_fields(page, "acme")) if "required" in found.lower()]


@pytest.mark.parametrize("html", [
    '<label for="a">First name*Required</label><input id="a">', '<label for="a">First name (required)</label><input id="a">',
    '<label for="a">First name <span>Required</span></label><input id="a">',
    '<label for="a">First name [required]</label><input id="a">',
])
def test_the_word_on_its_own_or_in_brackets_is_a_mark(page, html):
    page.set_content(f"<form>{html}</form>")
    assert read_fields(page, "acme")[0].required
    assert len(success.unread_labels(page, [])) == 1


def test_a_page_that_states_its_star_rule_makes_an_unstarred_labelled_field_optional(page):
    fields = read(page, '<p>Fields marked * are required.</p><label for="w">Why this role?</label><textarea id="w"></textarea>')
    assert not fields["Why this role?"].required and not fields["Why this role?"].unsure


def test_a_mark_on_a_named_group_holds_for_the_boxes_in_it(page):
    # As saved from a public Personio form: the mark stands on the group's own heading, not on "First" or "Last".
    fields = read(page, '<div role="group" aria-labelledby="g"><span id="g">Name<span aria-hidden="true">*</span>'
                        '<span> (required)</span></span><div><label for="a">First</label><input id="a"></div>'
                        '<div><label for="b">Last</label><input id="b"></div></div>'
                        '<label for="p">Phone</label><input id="p">')
    assert [(n, fields[n].required) for n in ("First", "Last", "Phone")] == [("First", True), ("Last", True), ("Phone", False)]
    assert fields["First"].help == "Name* (required)"


@pytest.mark.parametrize("html", [
    '<label for="a">Phone required</label><input id="a">', '<label for="a">Portfolio - required</label><input id="a">',
    '<label for="a">Sponsorship required</label><input id="a">',
    '<fieldset><legend>Office required</legend><label><input type="radio" name="o">A</label>'
    '<label><input type="radio" name="o">B</label></fieldset>',
])
def test_the_word_at_the_end_of_a_short_label_marks_it(page, html):
    page.set_content(f"<form>{html}</form>")
    assert read_fields(page, "acme")[0].required
    assert len(success.unread_labels(page, [])) == 1
