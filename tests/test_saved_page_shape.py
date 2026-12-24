"""A saved page keeps what decides what a box can hold, so a fault of that kind is reproduced without the site."""

import json

from hireloop import pages
from hireloop.browser import open_page


def test_the_rules_of_a_box_are_saved_and_its_value_is_not():
    with open_page() as page:
        page.set_content('<form><input id="a" inputmode="numeric" pattern="[0-9]*" maxlength="12" min="1" max="9" '
                         'step="1" value="150000"></form>')
        saved = json.dumps(pages.structure(page.main_frame))
    for name in ("inputmode", "pattern", "maxlength", "min", "max", "step"):
        assert f'"{name}"' in saved
    assert "150000" not in saved
