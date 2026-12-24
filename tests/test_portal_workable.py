"""Shapes seen on Workable forms (tuning company), rebuilt as local pages."""

import pytest

from hireloop.reader import read_fields
from tests.test_agent import page, serve  # noqa: F401  (fixtures)

PHONE = """<form><label for="phone">Phone *</label>
<div class="tel"><div class="country"><button type="button">+1</button>
<ul role="listbox" hidden><li role="option">United States +1</li></ul></div>
<input id="phone" type="tel" required></div></form>"""


@pytest.mark.parametrize("kind, control", [("tel", "text"), ("text", "typeahead")])
def test_a_phone_box_beside_a_country_list_is_typed(page, kind, control):
    serve(page, PHONE.replace('type="tel"', f'type="{kind}"'))
    page.goto("https://apply.example.test/j/1")
    [field] = [f for f in read_fields(page, "Acme") if f.label.startswith("Phone")]
    assert field.control == control
