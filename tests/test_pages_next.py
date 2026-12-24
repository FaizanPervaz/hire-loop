"""Several pages: press Next, and call a run ready only when it really is (ini-51r.43 item 1)."""

import pytest

from hireloop import agent
from hireloop.browser import open_page

URL = "https://careers.acme.test/jobs/1"
ONE = """<label for="first_name">First Name*</label><input id="first_name" name="first_name" required>"""
TWO = """<label for="email">Email*</label><input id="email" name="email" type="email" required>"""


def posted(buttons_one='<button type="submit" name="next" value="1">Next</button>', two=TWO,
           end='<button type="submit">Hand in</button>'):
    """A server-rendered form: page two arrives only when page one is posted."""
    return (f'<form method="post" action="{URL}/1">{ONE}{buttons_one}</form>',
            f'<form method="post" action="{URL}/2">{two}{end}</form>')


def single(body):
    return f'<form>{ONE}{body}</form>'


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


def run_on(page, tmp_path, first, second=None):
    sent = []

    def serve(route):
        request = route.request
        if request.method == "POST":
            sent.append(request.url)
        body = second if request.method == "POST" and request.url.endswith("/1") else first
        route.fulfill(body=body, content_type="text/html")

    page.route("**/*", serve)
    try:
        end = agent.run(page, URL, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path="profiles/test.json", no_ai=True)
    finally:
        page.unroute("**/*")
    return end, sent


def test_next_is_pressed_and_the_last_page_is_filled_and_left_unsent(page, tmp_path):
    end, sent = run_on(page, tmp_path, *posted())
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert sent == [f"{URL}/1"]  # page one went on; the final button was never pressed
    assert page.locator("#email").input_value()


def test_a_page_that_stays_after_next_is_not_ready(page, tmp_path):
    end, _ = run_on(page, tmp_path, single('<button type="button">Next</button><button>Send application</button>'))
    assert end["outcome"] != "ready" and not end["success"]["last_page"]


def test_a_required_field_left_empty_on_an_earlier_page_keeps_the_run_from_being_ready(page, tmp_path):
    first, second = posted()
    first = first.replace('<button type="submit"', '<label for="z">Zorp*</label><input id="z" required><button type="submit" formnovalidate')
    end, _ = run_on(page, tmp_path, first, second)
    assert end["outcome"] != "ready" and not end["success"]["ok"]


def test_no_final_button_is_not_ready(page, tmp_path):
    end, _ = run_on(page, tmp_path, single(""))
    assert end["outcome"] != "ready" and not end["success"]["submit_reached"]


@pytest.mark.parametrize("name", ["Hand in", "Send", "Submit application"])
def test_a_final_button_is_never_taken_for_next(page, tmp_path, name):
    end, sent = run_on(page, tmp_path, f'<form method="post" action="{URL}/9">{ONE}<button type="submit">{name}</button></form>')
    assert sent == [] and end["success"]["submit_reached"]


def test_enter_cannot_send_a_form_whose_button_is_final(page, tmp_path):
    run_on(page, tmp_path, single("<button>Hand in</button>"))
    page.press("#first_name", "Enter")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__hireloopBlockedSubmits") >= 1


def test_a_frame_that_goes_away_while_being_read_is_skipped():
    """qa2, Personio: "Frame.frame_element: Frame has been detached" ended the run."""
    from hireloop.reader import _frame_path

    class Gone:
        parent_frame = object()

        def frame_element(self):
            raise agent.PlaywrightError("Frame.frame_element: Frame has been detached")

    assert _frame_path(Gone()) is None
