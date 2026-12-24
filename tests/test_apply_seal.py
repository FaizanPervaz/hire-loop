"""X7: the plain "Apply" that opens a form is let through only until something was put into one."""

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls

# The field sits in a shadow root, so the barrier's look for e-mail boxes does not see it.
PAGE = """<div id="host"></div><div role="button" id="apply" onclick="window.sent = (window.sent || 0) + 1">Apply now</div>
<label for="n">Name</label><input id="n">
<script>document.getElementById('host').attachShadow({mode: 'open'}).innerHTML = '<input type="email">';</script>"""


@pytest.fixture
def page():
    with open_page() as opened:
        opened.route("**/*", lambda r: r.fulfill(body=PAGE, content_type="text/html"))
        opened.goto("https://jobs.example.test/1")
        yield opened


def presses(page):
    page.locator("#apply").click()
    return page.evaluate("window.sent || 0")


def test_apply_opens_a_form_until_the_first_fill_and_never_after(page):
    assert presses(page) == 1  # nothing filled yet: this is how a form is opened
    Controls(page).set_value([{"by": "id", "value": "n"}], "Robin")
    assert presses(page) == 1
    page.goto("https://jobs.example.test/2")  # a later page of the same run, such as a review page
    assert presses(page) == 0


def test_the_page_cannot_open_the_barrier_again(page):
    Controls(page).set_value([{"by": "id", "value": "n"}], "Robin")
    page.evaluate("() => { try { Object.defineProperty(window, '__hireloopSeal', {value: () => 0}) } catch (e) {} }")
    page.evaluate("window.__hireloopSeal()")
    assert presses(page) == 0


def test_taking_out_what_the_site_filled_seals_too(page):
    Controls(page).empty("text", [{"by": "id", "value": "n"}])
    assert presses(page) == 0
