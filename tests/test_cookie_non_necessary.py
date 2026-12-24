"""The banner as read from two public Teamtailor forms: decline what is optional, never accept."""

import pytest

from hireloop import cookies
from hireloop.browser import open_page
from hireloop.controls import Controls

BANNER = """<div class="cookie-banner"><p>We use cookies.</p>
<button>Accept all cookies</button><button onclick="this.parentElement.remove(); window.declined = 1">{words}</button>
<button>Cookie preferences</button></div>"""


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


@pytest.mark.parametrize("words", [
    "Decline all non-necessary cookies", "Reject all non-essential cookies", "Decline unnecessary cookies",
    "Reject all optional cookies", "Decline all",
])
def test_the_decline_button_is_pressed(page, words):
    page.set_content(BANNER.format(words=words))
    assert cookies.dismiss(page, Controls(page)) == "declined"
    assert page.evaluate("window.declined") == 1


@pytest.mark.parametrize("words", ["Decline all but accept analytics", "Accept all non-necessary cookies"])
def test_nothing_that_accepts_is_ever_pressed(page, words):
    page.set_content("<script>window.declined = 0</script>" + BANNER.format(words=words))
    assert cookies.dismiss(page, Controls(page)) == "left"
