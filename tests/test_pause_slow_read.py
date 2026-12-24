"""A page that cannot be read in time is UNKNOWN: never "no check", never "no restriction", never "no form"
(ini-51r.44, arch K1 to K4). The delay is planted: the read of the page's words times out."""

import pytest
from playwright.sync_api import Locator, TimeoutError as PlaywrightTimeout

from hireloop import agent, pause
from hireloop.app import view
from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.restricted import UNKNOWN, UNREAD, restriction
from hireloop.runlog import read_run
from tests.test_pause import run, says, site  # noqa: F401

CHECK = "<p>Are you a person?</p><button type=button onclick='window.pressed = 1'>Yes</button>"
RESTRICTED = "<p>Access is temporarily restricted. We detected unusual activity.</p>"


def late_words(monkeypatch, times):
    """The first ``times`` reads of the page's words are late."""
    real, left = Locator.inner_text, [times]

    def slow(self, *args, **kwargs):
        if kwargs.get("timeout") == 2000 and left[0]:
            left[0] -= 1
            raise PlaywrightTimeout("planted: Timeout 2000ms exceeded")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Locator, "inner_text", slow)


def once(tmp_path, body):
    """One run on a made-up page: (end, loads of the page, whether its button was pressed, the log)."""
    loads = []
    with open_page() as page:
        page.route("**/*", lambda route: (loads.append(1), route.fulfill(body=body, content_type="text/html")))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "r",
                        profile_path="profiles/test.json", no_ai=True)
        pressed = page.evaluate("window.pressed === 1")
    return end, len(loads), pressed, read_run(tmp_path / "r" / f"{end['run_id']}.jsonl")[0]


@pytest.mark.parametrize("late", [2, 7])
def test_a_check_page_that_is_slow_to_read_is_still_a_check(site, tmp_path, monkeypatch, late):
    monkeypatch.setattr(pause, "WAIT_S", 2)
    late_words(monkeypatch, late)
    end, waits, _ = run(site, tmp_path, says(runs=tmp_path / "runs"))
    assert (end["outcome"], end["reason"]) == ("needs_person", "captcha") and len(waits) == 2


def test_a_restriction_read_late_still_ends_the_run_after_one_load(tmp_path, monkeypatch):
    late_words(monkeypatch, 3)
    end, loads, _, _ = once(tmp_path, RESTRICTED)
    assert end["outcome"] == "needs_person" and "restriction" in end["reason"] and loads == 1, end["reason"]


def test_a_page_never_readable_is_open_for_the_person_and_nothing_is_done_to_it(tmp_path, monkeypatch):
    late_words(monkeypatch, 999)
    end, loads, pressed, lines = once(tmp_path, CHECK)
    assert (end["outcome"], end["reason"]) == ("needs_person", UNREAD) and loads == 1 and not pressed
    card = view.summary(lines)
    assert card["state"] == "open" and card["now"] == UNREAD


def test_a_page_with_truly_no_form_ends_as_before(tmp_path, monkeypatch):
    late_words(monkeypatch, 2)
    end, loads, _, _ = once(tmp_path, "<p>Thank you for your interest.</p>")
    assert end["outcome"] == "failed" and "no application form" in end["reason"] and loads == 1, end["reason"]


def test_a_form_that_is_slow_but_fine_is_filled(tmp_path, monkeypatch):
    real, late = pause.look, [1, 1]
    monkeypatch.setattr(pause, "look", lambda page: UNKNOWN if late and late.pop() else real(page))
    end, _, _, lines = once(tmp_path, '<form><label for="first_name">First Name*</label><input id="first_name" '
                                      'required><button>Submit application</button></form>')
    assert end["outcome"] == "ready" and not late, end["reason"]


def test_a_closed_page_is_not_unknown():
    with open_page() as page:
        page.close()
        for ask in (restriction, pause.look):
            with pytest.raises(Exception, match="closed"):
                ask(page)


def test_a_frame_that_cannot_be_read_is_not_a_page_without_a_form(monkeypatch):
    with open_page() as page:
        page.set_content("<p>Apply</p>")
        assert Controls(page).form_shows() is False
        monkeypatch.setattr(page.main_frame, "locator", lambda *a, **k: (_ for _ in ()).throw(PlaywrightTimeout("late")))
        assert Controls(page).form_shows() is UNKNOWN


# K1 and K2 share one read, so each is held alone here: a delay at the one does not reach the other.

def test_a_look_that_cannot_read_is_never_no_check(tmp_path, monkeypatch):  # K1
    monkeypatch.setattr(pause, "look", lambda page: UNKNOWN)
    end, loads, pressed, _ = once(tmp_path, CHECK)
    assert (end["outcome"], end["reason"]) == ("needs_person", UNREAD) and loads == 1 and not pressed


def test_a_restriction_that_cannot_be_read_is_never_no_restriction(tmp_path, monkeypatch):  # K2
    monkeypatch.setattr(pause, "look", lambda page: "clear")  # only the restriction's read is late
    late_words(monkeypatch, 999)
    end, loads, _, _ = once(tmp_path, RESTRICTED)
    assert (end["outcome"], end["reason"]) == ("needs_person", UNREAD) and loads == 1
