"""With the window in a person's hands, nothing on the page can send the application (systemdesign §12)."""

import argparse

import pytest

from hireloop import agent
from hireloop.browser import open_page

PAGE = """<!doctype html><meta charset="utf-8"><form action="/submitted" method="post">
<input id="name" name="name">
<button type="button" id="byfetch" onclick="fetch('/sent', {method: 'POST'})">Submit application</button>
<button type="button" id="beacon" onclick="navigator.sendBeacon('/sent', 'x')"><span id="inner">Send</span></button>
<div role="button" tabindex="0" id="div" onclick="fetch('/sent')" onkeydown="if (event.key !== 'Tab') fetch('/sent')">Apply now</div>
<button type="submit" id="plain">Go</button>
<button type="button" id="next" onclick="window.moved = true">Next</button></form>
<iframe id="emb" srcdoc="<button onclick=&quot;fetch('http://form.test/sent')&quot;>Submit application</button>"></iframe>"""


@pytest.fixture
def opened():
    sent = []
    with open_page() as page:
        def serve(route):
            if route.request.url.endswith(("/sent", "/submitted")):
                sent.append(route.request.url)
            route.fulfill(body=PAGE, content_type="text/html")

        page.context.route("**/*", serve)
        page.goto("http://form.test/")
        page.wait_for_timeout(300)
        yield page, sent


@pytest.mark.parametrize("ident", ["byfetch", "inner", "div", "plain"])
def test_a_click_on_a_submit_like_control_sends_nothing(opened, ident):
    page, sent = opened
    page.click(f"#{ident}")
    page.wait_for_timeout(300)
    assert sent == []


@pytest.mark.parametrize("ident,key", [("byfetch", "Enter"), ("beacon", "Space"), ("div", "Enter"), ("name", "Enter")])
def test_a_key_on_a_submit_like_control_sends_nothing(opened, ident, key):
    page, sent = opened
    page.press(f"#{ident}", key)
    page.wait_for_timeout(300)
    assert sent == []


def test_inside_an_iframe_too(opened):
    page, sent = opened
    page.frame_locator("#emb").get_by_role("button").click()
    page.wait_for_timeout(300)
    assert sent == []


def test_next_still_works(opened):
    page, _ = opened
    page.click("#next")
    assert page.evaluate("window.moved") is True


def test_the_browser_is_offline_before_the_person_gets_the_window(monkeypatch, tmp_path):
    reached = []
    with open_page() as page:
        page.set_content("<p>form</p>")

        class Person:
            def review(self, lines):
                reached.append(page.evaluate("navigator.onLine"))

        monkeypatch.setattr(agent, "open_page", lambda **kwargs: __import__("contextlib").nullcontext(page))
        end = {"run_id": "r", "outcome": "ready", "reason": None, "ai_calls": 0, "total_tokens": 0,
               "tokens_known": True, "list_cost_usd": 0.0, "duration_ms": 1}
        monkeypatch.setattr(agent, "run", lambda *args, **kwargs: end)
        (tmp_path / "r.jsonl").write_text("", encoding="utf-8")
        agent.command(argparse.Namespace(url="u", cache="c", profile="p", runs=str(tmp_path), no_ai=False,
                                         headed=False, assist=True, person=Person()))
    assert reached == [False]
