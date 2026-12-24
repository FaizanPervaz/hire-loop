"""One definition of success for both agents (spec §5), on a local form."""

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.success import evaluate

SUBMIT = [{"by": "role", "value": "button", "name": "Submit application"}]
DONE = """<form><input id="a" required value="x">
<fieldset class="checkbox" id="g" aria-required="true"><input type="checkbox" checked></fieldset>
<div class="select__control"><span class="select__single-value">Yes</span><input id="c" aria-required="true" role="combobox"></div>
<button>Submit application</button></form>"""


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def judge(page, html, readbacks=(True,), frame=None):
    page.set_content(html)
    return evaluate(Controls(page, SUBMIT, timeout_ms=1000), SUBMIT, readbacks, frame, read=())


def test_a_complete_form_succeeds(page):
    assert judge(page, DONE) == {"ok": True, "required_filled": True, "nothing_unread": True,
                                 "last_page": True, "readback_equal": True,
                                 "no_visible_errors": True, "submit_reached": True, "submit_not_pressed": True}


@pytest.mark.parametrize("check,html,readbacks", [
    ("required_filled", DONE.replace('required value="x"', "required"), (True,)),
    ("required_filled", DONE.replace("checkbox\" checked", "checkbox\""), (True,)),
    ("required_filled", DONE.replace('<span class="select__single-value">Yes</span>', ""), (True,)),
    ("readback_equal", DONE, (True, False)),
    ("no_visible_errors", DONE + '<p id="a-error">This field is required.</p>', (True,)),
    ("no_visible_errors", DONE + '<input aria-invalid="true">', (True,)),
    ("submit_reached", DONE.replace("<button>Submit application</button>", ""), (True,)),
    ("submit_not_pressed", DONE + "<script>document.forms[0].requestSubmit()</script>", (True,)),
])
def test_each_check_can_fail_alone(page, check, html, readbacks):
    page.goto("about:blank")
    result = judge(page, html, readbacks)
    assert [name for name, passed in result.items() if not passed] == ["ok", check]


def test_a_check_that_cannot_be_made_is_false(page):
    result = judge(page, DONE, frame=["iframe#missing"])
    assert not result["ok"] and not result["required_filled"] and not result["submit_reached"]
