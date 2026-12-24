"""A widget's own hidden form, sent as the page loads, is not the application being submitted."""

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls

PAGE = """<form id="application-form"><input name="name"><textarea></textarea><button type="button">x</button></form>
<form id="9bbb0bf3"><input type="hidden" name="t" value="1"></form>
<script>{script}</script>"""


@pytest.fixture
def page():
    with open_page() as opened:
        yield opened


def load(page, script):
    page.route("**/*", lambda route: route.fulfill(body=PAGE.format(script=script), content_type="text/html"))
    page.goto("https://jobs.example.test/apply")
    return Controls(page)


def test_a_bare_form_sent_on_load_is_cancelled_but_set_apart(page):
    controls = load(page, "document.getElementById('9bbb0bf3').submit();")
    assert controls.blocked_submits() == 1
    assert controls.set_plumbing_apart() == ["script form.submit() of a form with no field form#9bbb0bf3"]
    assert controls.blocked_submits() == 0
    assert page.url == "https://jobs.example.test/apply", "it was still cancelled"


@pytest.mark.parametrize("script", [
    "document.getElementById('application-form').submit();",
    "document.getElementById('application-form').requestSubmit();",
])
def test_the_application_form_sent_on_load_still_counts(page, script):
    controls = load(page, script)
    assert controls.set_plumbing_apart() == [] and controls.blocked_submits() == 1


def test_anything_after_the_start_counts_even_a_bare_form(page):
    controls = load(page, "")
    assert controls.set_plumbing_apart() == []
    page.evaluate("document.getElementById('9bbb0bf3').submit()")
    assert controls.blocked_submits() == 1


@pytest.mark.parametrize("inner", ["<button>Send</button>", '<input type="submit">', '<input type="file" name="cv">',
                                   '<input type="image" src="x.png">'])
def test_a_form_that_could_be_the_application_is_never_set_apart(page, inner):
    controls = load(page, f"const f = document.getElementById('9bbb0bf3'); f.innerHTML = '{inner}'; f.submit();")
    assert controls.set_plumbing_apart() == [] and controls.blocked_submits() == 1
