"""When Next may be pressed, and when the run stops and shows the page (ini-51r.43, ruling of rule 3).

Next here only shows another part of the page and posts nothing, so these tests are about the button
alone; whether a page may be posted is tested elsewhere. "Beside" the button means the smallest block
that holds the button and no field, and the text the button is described by; never the whole page,
because every application form says "apply" somewhere.
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop.browser import open_page
from hireloop.controls import Controls, SubmitRefused
from hireloop.success import evaluate

ANY = [{"by": "css", "value": "button[type=submit], input[type=submit], form button:not([type])"}]
FIELD = '<label for="a">Your name *</label><input id="a" name="a" value="Jordan">'
STEP = "<p>Step 1 of 3</p>"


def next_button(name="Next", more=""):
    return f'<button type="button" id="go" onclick="window.moved = true" {more}>{name}</button>'


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def show(page, html):
    page.goto("about:blank")
    page.set_content(html)
    return Controls(page, ANY, timeout_ms=1000)


def press(page, html):
    controls = show(page, html)
    button = controls.next_button()
    assert button is not None, "the test page has no Next the agent sees"
    controls.click(button)
    return page.evaluate("window.moved === true")


def refused(page, html) -> str:
    """The reason the click was refused with; the button must not have worked either."""
    with pytest.raises(SubmitRefused) as why:
        press(page, html)
    assert page.evaluate("window.moved") is None
    return str(why.value)


# pressed: another page is announced, or the final button is on the page too

@pytest.mark.parametrize("announced", [
    "<p>Step 1 of 3</p>", "<h1>Backend Engineer &ndash; page 1 of 2</h1>", "<p>1 / 3</p>",
    '<ol><li aria-current="step">Details</li><li>Questions</li></ol>',
    '<div role="progressbar" aria-valuenow="1" aria-valuemin="1" aria-valuemax="3" aria-label="Step"></div>'])
def test_next_is_pressed_while_another_page_is_announced(page, announced):
    assert press(page, f"{announced}<form>{FIELD}{next_button()}</form>")


def test_the_word_apply_elsewhere_on_the_page_does_not_stop_next(page):
    title = "<h1>Apply for Backend Engineer</h1><p>Submit your application in three steps.</p>"
    assert press(page, f"{title}{STEP}<form>{FIELD}<div>{next_button()}</div></form>")


def test_a_later_step_called_review_does_not_stop_next_on_the_first(page):
    steps = '<ol><li aria-current="step">Details</li><li>Review and submit</li></ol>'
    assert press(page, f"{steps}<form>{FIELD}<div>{next_button()}</div></form>")


def test_next_is_pressed_when_the_final_button_is_on_the_page_too(page):
    final = "<footer><button type=submit>Hand in</button></footer>"
    assert press(page, f"<form>{FIELD}<div>{next_button()}</div>{FIELD.replace('a', 'b', 1)}{final}</form>")


# refused: the button may be the end

@pytest.mark.parametrize("text", [
    "Review", "This will submit your application.", "You apply with the next click.", "We send it to the company.",
    "Finish", "Complete your application"])
@pytest.mark.parametrize("name", ["Next", "Continue"])
def test_words_of_sending_beside_the_button_stop_the_run(page, text, name):
    html = f"{STEP}<form>{FIELD}<div><p>{text}</p>{next_button(name)}</div></form>"
    assert "beside" in refused(page, html)


def test_words_of_sending_the_button_is_described_by_stop_the_run(page):
    described = '<span id="d" hidden>Sends your application</span>'
    assert "beside" in refused(page, f"{described}{STEP}<form>{FIELD}{next_button('Continue', 'aria-describedby=d')}</form>")


@pytest.mark.parametrize("announced", [
    "", "<p>Step 3 of 3</p>", "<p>3 / 3</p>", '<ol><li>Details</li><li aria-current="step">Questions</li></ol>',
    '<div role="progressbar" aria-valuenow="3" aria-valuemin="1" aria-valuemax="3" aria-label="Step"></div>'])
def test_no_further_page_announced_and_no_final_button_stops_the_run(page, announced):
    assert "no further page" in refused(page, f"{announced}<form>{FIELD}{next_button('Continue')}</form>")


def test_a_number_that_is_no_page_count_announces_nothing(page):
    text = "<p>We answer 1 of 3 applicants within 24/7 hours.</p>"
    assert "no further page" in refused(page, f"{text}<form>{FIELD}{next_button()}</form>")


def test_a_name_that_was_learned_is_held_to_the_same_rule(page):
    controls = show(page, f"<form>{FIELD}{next_button('Weiter')}</form>")
    with pytest.raises(SubmitRefused):
        controls.click(controls.next_button(known="Weiter"))


# the page barrier, below the agent: only the agent's own click may move a page on

@pytest.fixture
def site():
    """A real form on this PC. Yields its address and what was posted to it."""
    posted = []

    class Form(BaseHTTPRequestHandler):
        def do_GET(self):
            body = f'{STEP}<form method="post" action="/save">{FIELD}<button id="go">Next</button></form>'.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            posted.append(self.path)
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.do_GET()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Form)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", posted
    server.shutdown()
    server.server_close()


def test_the_agents_own_next_goes_on_here(page, site):
    page.goto(site[0])
    controls = Controls(page, ANY, timeout_ms=1000)
    controls.click(controls.next_button())
    page.wait_for_timeout(400)
    assert site[1] == ["/save"]


@pytest.mark.parametrize("how", ["enter", "script"])
def test_nothing_else_moves_the_page_on(page, site, how):
    page.goto(site[0])
    if how == "enter":
        page.press("#a", "Enter")
    else:
        page.evaluate("document.getElementById('go').click()")
    page.wait_for_timeout(400)
    assert site[1] == []


# one meaning of Next in every place

@pytest.mark.parametrize("name", ["Next", "Next step", "Continue", "Save and continue", "Save & continue", "Proceed"])
def test_what_the_agent_presses_as_next_is_never_a_final_button(page, name):
    controls = show(page, f"{STEP}<form>{FIELD}<button>{name}</button></form>")
    assert controls.next_button() is not None
    result = evaluate(controls, ANY, (True,), None, read=("Your name",))
    assert not result["last_page"] and not result["submit_reached"] and not result["ok"]


def test_an_announced_next_page_means_this_is_not_the_last_whatever_the_button_says(page):
    controls = show(page, f"{STEP}<form>{FIELD}<button>Weiter</button></form>")
    result = evaluate(controls, ANY, (True,), None, read=("Your name",))
    assert not result["last_page"] and not result["ok"]


def test_the_last_announced_page_with_a_final_button_is_ready(page):
    controls = show(page, f"<p>Step 3 of 3</p><form>{FIELD}<button>Hand in</button></form>")
    assert evaluate(controls, ANY, (True,), None, read=("Your name",))["ok"]
