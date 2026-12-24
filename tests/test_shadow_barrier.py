"""A form inside a shadow root cannot be sent either: its submit event never reaches the window."""

import pytest

from hireloop.browser import open_page

FORM = """<div id="host"></div><script>
  document.getElementById('host').attachShadow({mode: 'MODE'}).innerHTML =
      '<form method="post" action="/sent"><input name="q" id="q">BUTTON</form>';
</script>"""


@pytest.mark.parametrize("mode", ["open", "closed"])
@pytest.mark.parametrize("button", ["", "<button>Next</button>", "<button>Send</button>"])
def test_nothing_leaves_a_shadow_form(mode, button):
    posted = []
    with open_page() as page:
        def serve(route):
            if route.request.method == "POST":
                posted.append(route.request.url)
            route.fulfill(body=FORM.replace("MODE", mode).replace("BUTTON", button), content_type="text/html")

        page.route("**/*", serve)
        page.goto("https://jobs.example.test/apply")
        box = page.locator("#q") if mode == "open" else None
        if box:
            box.fill("x")
            box.press("Enter")
            if button:
                page.locator("#host button").click()
        else:  # a closed root cannot be reached from outside: the keyboard can
            page.keyboard.press("Tab")
            page.keyboard.type("x")
            page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        assert posted == []
