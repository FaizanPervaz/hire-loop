"""A cookie banner that no id, class or role names is still one: it is fixed to the window and speaks of cookies."""

from hireloop import cookies
from hireloop.browser import open_page
from hireloop.controls import Controls


def shown(body):
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        page.goto("https://jobs.example.test/1")
        said = cookies.dismiss(page, Controls(page))
        return said, page.locator("#banner").count()


BANNER = ('<div id="banner" style="position:fixed;bottom:0;left:0;right:0;height:60%">This website uses cookies. '
          '<button type="button" onclick="window.accepted=true">Accept all cookies</button>'
          '<button type="button" onclick="this.parentElement.remove()">Decline all non-necessary cookies</button></div>')


def test_it_is_declined():
    assert shown("<p>A job</p>" + BANNER) == ("declined", 0)


def test_the_same_words_in_the_running_page_are_no_banner():
    assert shown('<div id="banner">We bake cookies.<button type="button">Close</button></div>') == (None, 1)
