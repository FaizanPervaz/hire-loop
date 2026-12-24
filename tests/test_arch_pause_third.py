"""arch, third read of the pause: a challenge nobody sees, and a form that goes on by whole pages."""

import pytest

from hireloop import pause
from tests.test_pause import pages, passes, window  # noqa: F401

FRAME = '<iframe src="/recaptcha/api2/bframe" width="400" height="580"></iframe>'
HIDDEN = {"visibility": f'<div style="visibility:hidden;position:absolute;top:-10000px">{FRAME}</div>',
          "opacity": f'<div style="opacity:0;position:absolute;top:-10000px">{FRAME}</div>'}
POST = '<form method="post" action="/posted"><button id="yes">{}</button></form>'


@pytest.mark.parametrize("how", sorted(HIDDEN))
def test_a_challenge_nobody_sees_is_no_check(pages, monkeypatch, how):
    base, served, posts = pages
    served["/c"] = (HIDDEN[how] + POST.format("Submit"),) * 2
    monkeypatch.setattr(pause, "WAIT_S", 3)
    window(base + "/c", passes)
    assert posts == []


def test_a_challenge_a_person_sees_may_post(pages):
    """The twin: the same frame, on the screen."""
    base, served, posts = pages
    served["/c"] = (FRAME + POST.format("Yes"), "<input type=text>")
    window(base + "/c", passes)
    assert posts == ["/posted"]


def test_the_last_page_of_a_form_of_whole_pages_is_not_sent(pages, monkeypatch):
    base, served, posts = pages
    served["/a"] = ('<input id="n" type="text"><button type="button" id="go" onclick="location.href=\'/b\'">Next</button>',) * 2
    served["/b"] = ("<p>Are you a person?</p>" + POST.format("Submit"),) * 2
    monkeypatch.setattr(pause, "WAIT_S", 3)

    def act(shown):
        shown.locator("#n").fill("Anna Example")
        shown.locator("#go").click()
        shown.wait_for_url("**/b")
        shown.locator("#yes").click()

    window(base + "/a", act)
    assert posts == []
