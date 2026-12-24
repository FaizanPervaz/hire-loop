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


def framed(page):
    """The application page with a widget frame whose bare form is sent as it loads."""
    pages = {"/apply": PAGE.format(script="") + '<iframe name="w" src="/widget"></iframe><button type="submit" '
             'form="application-form">Submit application</button>',
             "/widget": '<form id="x"><input type="hidden"></form><script>document.getElementById("x").submit()</script>',
             "/other": "<p>loaded something else</p>"}
    page.route("**/*", lambda route: route.fulfill(body=pages[route.request.url.split("test")[1]],
                                                   content_type="text/html"))
    page.goto("https://jobs.example.test/apply")
    page.frame(name="w").wait_for_load_state()
    return Controls(page)


def test_a_frame_that_loads_something_else_hides_no_later_submit(page):
    controls = framed(page)
    assert controls.set_plumbing_apart() and controls.blocked_submits() == 0
    page.frame(name="w").goto("https://jobs.example.test/other")
    assert controls.blocked_submits() == 0, "never below zero"
    page.get_by_role("button", name="Submit application").click()
    assert controls.blocked_submits() == 1, "a real attempt is seen"


def test_a_field_that_stands_outside_its_form_makes_it_no_widget(page):
    controls = load(page, "const i = document.createElement('input'); i.setAttribute('form', '9bbb0bf3'); "
                          "document.body.appendChild(i); document.getElementById('9bbb0bf3').submit();")
    assert controls.set_plumbing_apart() == [] and controls.blocked_submits() == 1
