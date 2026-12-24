"""Step 2: in the window the person signs in by hand. What may send is judged by what the server gets
(ini-51r.44, arch G4 to G10). A stand-in presses; the window is not shown."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop.browser import open_page, signin_barrier

USER = '<input name="email" type="email">'
PASSWORD = '<input name="password" type="password">'


def form(*boxes, button="Sign in"):
    return f'<form method="post" action="/sent">{"".join(boxes)}<button id="go">{button}</button></form>'


@pytest.fixture
def site():
    seen = {"pages": {}, "posts": []}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body):
            data = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.answer(seen["pages"].get(self.path, "<p>nothing</p>"))

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen["posts"].append(self.path)
            self.answer("<p>ok</p>")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["base"] = f"http://127.0.0.1:{server.server_port}"
    yield seen
    server.shutdown()
    server.server_close()


def sent(site, body, act, portal=("127.0.0.1",)):
    """Open the page in a sign-in window, let ``act`` be the person; how often the server got a POST."""
    site["pages"]["/p"] = body
    with open_page(barrier=signin_barrier(portal)) as page:
        page.goto(site["base"] + "/p")
        act(page)
        page.wait_for_timeout(700)
    return len(site["posts"])


def type_all(page):
    for box in page.locator("input:not([type=file]):not([type=radio]):not([type=checkbox]):not([type=search])").all():
        if box.is_visible():
            box.fill("1" if box.get_attribute("maxlength") == "1" else "a@example.com")


def press(page):
    type_all(page)
    page.locator("#go").click()


def enter(page):
    type_all(page)
    page.locator("input:visible").last.press("Enter")


CODE6 = "".join('<input name="d" maxlength="1" inputmode="numeric">' for _ in range(6))
ACCOUNT = {"sign in": form(USER, PASSWORD), "sign in to apply": form(USER, PASSWORD, button="Sign in to apply"),
           "sign up": form('<input name="first">', '<input name="last">', USER, PASSWORD, PASSWORD,
                           '<input type="checkbox" name="news">', button="Create account"),
           "address first": form(USER, button="Continue with e-mail"),
           "one code box": form('<input name="c" autocomplete="one-time-code">', button="Verify"),
           "six code boxes": form(CODE6, button="Verify and submit")}


@pytest.mark.parametrize("name", sorted(ACCOUNT))
@pytest.mark.parametrize("act", [press, enter], ids=["button", "enter"])
def test_an_account_form_sends(site, name, act):
    assert sent(site, ACCOUNT[name], act) == 1


NOT_ACCOUNT = {
    "password and a file": form(USER, PASSWORD, '<input type="file" name="cv">'),
    "password and a text area": form(USER, PASSWORD, '<textarea name="why"></textarea>'),
    "five boxes and a password": form(*[f'<input name="b{n}">' for n in range(5)], PASSWORD, button="Send"),
    "a list beside a password": form(USER, PASSWORD, "<select name='s'><option>a</option></select>"),
    "radio buttons beside a password": form(USER, PASSWORD, "<input type='radio' name='r' value='y'>"),
    "an application": form('<input name="first">', USER, button="Submit application"),
    "one plain box": form('<input name="salary">', button="Send"),
}


@pytest.mark.parametrize("name", sorted(NOT_ACCOUNT))
def test_anything_else_sends_nothing(site, name):
    assert sent(site, NOT_ACCOUNT[name], press) == 0


@pytest.mark.parametrize("script", ["document.forms[0].submit()", "document.forms[0].requestSubmit()"])
def test_a_script_cannot_send_what_is_no_account_form(site, script):
    assert sent(site, NOT_ACCOUNT["an application"], lambda page: page.evaluate(script)) == 0


def test_after_a_form_was_typed_into_no_account_form_sends_any_more(site):
    """arch G8: otherwise an application leaves by its last step, "create a password and send"."""
    two_steps = ('<div id="a"><input name="first"><input name="city"><button type="button" id="next" '
                 'onclick="a.remove(); b.hidden = false">Next</button></div><div id="b" hidden>'
                 + form(PASSWORD, button="Create a password and send") + "</div>")

    def act(page):
        page.locator("input[name=first]").fill("Robin")
        page.evaluate("() => { document.getElementById('a').remove(); document.getElementById('b').hidden = false }")
        press(page)

    assert sent(site, two_steps, act) == 0
    stopped = []
    site["pages"]["/p"] = two_steps
    with open_page(barrier=signin_barrier(("127.0.0.1",))) as page:
        page.goto(site["base"] + "/p")
        page.locator("input[name=first]").fill("Robin")
        page.locator("#next").click()  # "Next" too does nothing in a window a form was typed into
        stopped.append(page.locator("input[name=first]").count())
    assert stopped == [1]
    assert sent(site, ACCOUNT["sign in"], press) == 1  # the twin: a window nothing was typed into


def test_a_search_box_and_a_cookie_banner_are_no_hand_on_an_application(site):
    body = ('<input type="search" name="q"><div id="cookie-banner"><input name="x"></div>' + ACCOUNT["sign in"])

    def act(page):
        page.locator("input[type=search]").fill("jobs")
        page.locator("input[name=x]").fill("y")
        page.locator("input[name=email]").fill("a@example.com")
        page.locator("input[name=password]").fill("pw")
        page.locator("#go").click()

    assert sent(site, body, act) == 1


@pytest.mark.parametrize("button, works", [("Send", False), ("Bewerbung absenden", False), ("Continue", True),
                                           ("Not now", True)])
def test_on_the_portal_a_page_without_an_account_form_does_nothing_but_step_on(site, button, works):
    """arch G9: behind the sign-in the portal may hold a draft, ready to send with one press."""
    body = (f'<p>Your draft</p><div role="button" id="go" onclick="fetch(\'/sent\', {{method: \'POST\'}})">{button}'
            "</div>")
    assert sent(site, body, lambda page: page.locator("#go").click()) == (1 if works else 0)


def test_another_host_is_free_but_never_sends_a_file_or_a_text_area(site):
    """arch G10: a sign-in by another service."""
    free = "<div role='button' id='go' onclick=\"fetch('/sent', {method: 'POST'})\">Allow</div>"
    assert sent(site, free, lambda p: p.locator("#go").click(), portal=("jobs.example.test",)) == 1
    site["posts"].clear()
    assert sent(site, NOT_ACCOUNT["password and a text area"], press, portal=("jobs.example.test",)) == 0


def test_no_other_barrier_lets_a_sign_in_through(site):
    site["pages"]["/p"] = ACCOUNT["sign in"]
    with open_page() as page:
        page.goto(site["base"] + "/p")
        press(page)
        page.wait_for_timeout(700)
    assert site["posts"] == []
