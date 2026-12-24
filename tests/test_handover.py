"""The person sends it themselves (ini-51r.42): only a real hand, our own hand shut, "sent" only when seen."""

import inspect
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import agent, handover, store
from hireloop.browser import SUBMIT_BARRIER, open_page, send_barrier
from hireloop.controls import Controls, SubmitRefused

THANKS = "<p>Thank you for applying.</p>"


def form(button='<button id="go">Submit application</button>', more="", script=""):
    return (f'<form method="post" action="/posted"><input id="n" name="n" type="text">{more}{button}</form>'
            f"<script>{script}</script>")


@pytest.fixture
def site():
    """One page at /f; every POST is counted and answered with what ``after`` says."""
    seen = {"page": form(), "after": THANKS, "status": 200, "posts": 0}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body, status=200):
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.answer(seen["page"])

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen["posts"] += 1
            self.answer(seen["after"], seen["status"])

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/f"
    yield seen
    server.shutdown()
    server.server_close()


def window(site, tmp_path, act):
    """Hand the page over and let ``act`` be the person. Returns what the window says at its end."""
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.goto(site["url"])
        return handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: True, at_window=act)


def mouse(page):
    page.locator("#go").click()
    page.wait_for_timeout(800)


def test_a_click_of_the_hand_sends_once_and_is_seen(site, tmp_path):
    assert window(site, tmp_path, mouse) == handover.SENT and site["posts"] == 1


@pytest.mark.parametrize("key", ["Enter", " "])
def test_enter_or_space_on_the_button_is_a_hand(site, tmp_path, key):
    assert window(site, tmp_path, lambda p: (p.locator("#go").press(key), p.wait_for_timeout(800))) == handover.SENT


@pytest.mark.parametrize("page", [form(), form('<input id="go" type="submit" value="Bewerbung absenden">')])
def test_enter_in_a_text_box_sends_nothing(site, tmp_path, page):
    site["page"] = page
    said = window(site, tmp_path, lambda p: (p.locator("#n").press("Enter"), p.wait_for_timeout(800)))
    assert site["posts"] == 0 and said == handover.NOT_SENT


@pytest.mark.parametrize("script", [
    "document.getElementById('go').click()", "document.forms[0].submit()", "document.forms[0].requestSubmit()",
    "document.forms[0].dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}))",
    "window.__hireloopArm(''); window.__hireloopArm(); document.forms[0].submit()",
])
def test_a_script_sends_nothing_without_a_hand(site, tmp_path, script):
    assert window(site, tmp_path, lambda p: (p.evaluate(script), p.wait_for_timeout(800))) == handover.NOT_SENT
    assert site["posts"] == 0


@pytest.mark.parametrize("button, script", [
    ('<button id="go">Bewerbung absenden</button>', ""),
    ('<a id="go" href="#">Los</a>', "go.onclick = () => document.forms[0].submit()"),
])
def test_the_name_of_the_button_does_not_decide(site, tmp_path, button, script):
    site["page"] = form(button, script=script)
    assert window(site, tmp_path, mouse) == handover.SENT and site["posts"] == 1


def test_a_double_click_sends_once(site, tmp_path):
    window(site, tmp_path, lambda p: (p.locator("#go").dblclick(), p.wait_for_timeout(1000)))
    assert site["posts"] == 1


def test_an_error_page_lets_the_person_send_again(site, tmp_path):
    site["after"] = form() + "<p>Please correct your phone number.</p>"
    said = window(site, tmp_path, lambda p: (mouse(p), p.wait_for_timeout(2500), mouse(p)))
    assert site["posts"] == 2 and said == handover.CANNOT_TELL


@pytest.mark.parametrize("after, status", [
    ("<p>Vielen Dank für Ihre Bewerbung.</p>", 200), (THANKS, 500), (THANKS + "<textarea></textarea>", 200),
], ids=["another language", "refused", "form still there"])
def test_anything_unclear_is_cannot_tell(site, tmp_path, after, status):
    site["after"], site["status"] = after, status
    assert window(site, tmp_path, mouse) == handover.CANNOT_TELL


def test_nothing_of_ours_acts_after_the_door(site, tmp_path):
    with open_page() as page:
        page.goto(site["url"])
        controls = Controls(page)
        controls.shut()
        held = {name: getattr(Controls, name) for name in dir(Controls)
                if getattr(getattr(Controls, name), "changes_the_page", False)}
        assert {"click", "press", "set_value", "select_option", "check", "set_file", "empty", "open_form"} <= set(held)
        for name, method in held.items():
            arguments = [None] * (len(inspect.signature(method).parameters) - 1)
            with pytest.raises(SubmitRefused):
                method(Controls(page), *arguments)  # also a new control layer on the same browser


@pytest.mark.parametrize("url, fictional, private, expected", [
    ("http://127.0.0.1:8/f", True, False, True), ("https://jobs.example.test/f", False, True, True),
    ("https://jobs.example.test/f", True, True, False), ("https://jobs.example.test/f", False, False, False),
    ("https://jobs.example.test/f", None, True, False), ("", False, True, False),
])
def test_who_may_get_a_window_that_sends(tmp_path, url, fictional, private, expected):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({} if fictional is None else {"fictional": fictional}), encoding="utf-8")
    assert handover.may_release(url, path, private) is expected
    assert handover.may_release(url, tmp_path / "missing.json", private) is False  # no profile: no window


def test_no_other_browser_gets_the_releasing_script():
    assert "const sendToken = null;" in SUBMIT_BARRIER and 'const sendToken = "t";' in send_barrier("t")


@pytest.mark.parametrize("outcome, reason, opens", [
    ("ready", None, True), ("needs_person", "no answer for required unknown question: x", True),
    ("failed", "checks failed: required_filled", True), ("needs_person", "captcha", False),
    ("needs_person", "this site shows a restriction, so I stopped", False), ("failed", "no form fields found", False),
])
def test_when_a_window_is_opened(outcome, reason, opens):
    assert handover.may_open_window(outcome, reason) is opens


def test_what_was_sent_is_kept_and_whose_word_it_is(tmp_path):
    database = tmp_path / "h.db"
    key = handover.job_key("https://a.test/jobs/1?src=x")
    assert key == handover.job_key("https://a.test/jobs/1/") and store.sent(database, key) is None
    store.mark_sent(database, key, "sent", "you")
    assert store.sent(database, key)["said_by"] == "you"


def fetching(then="document.body.innerHTML = await answer.text()"):
    """A form sent by script, as most portals do: no page is left, no submit is made."""
    return form(script="document.forms[0].onsubmit = async e => { e.preventDefault(); "
                       "const answer = await fetch('/posted', {method: 'POST', body: 'x'}); " + then + " }")


def test_a_form_sent_by_script_is_seen(site, tmp_path):
    site["page"] = fetching()
    assert window(site, tmp_path, mouse) == handover.SENT and site["posts"] == 1


def test_a_double_click_on_a_script_form_sends_once(site, tmp_path):
    site["page"] = fetching()
    window(site, tmp_path, lambda p: (p.locator("#go").dblclick(), p.wait_for_timeout(1500)))
    assert site["posts"] == 1


def test_a_script_form_that_was_refused_can_be_sent_again(site, tmp_path):
    site["page"], site["status"] = fetching(then="0"), 422
    said = window(site, tmp_path, lambda p: (mouse(p), p.wait_for_timeout(2500), mouse(p)))
    assert site["posts"] == 2 and said == handover.CANNOT_TELL


def test_a_window_closed_before_the_answer_is_cannot_tell(site, tmp_path):
    """The request left; what became of it nobody saw. "not sent" here would send a person twice."""
    site["page"] = fetching()

    def act(page):
        page.route("**/posted", lambda route: None)  # never answered
        page.locator("#go").click()
        page.wait_for_timeout(500)

    assert window(site, tmp_path, act) == handover.CANNOT_TELL


def test_a_form_inside_a_frame(site, tmp_path):
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.route("**/outer", lambda r: r.fulfill(body='<iframe src="/f" width="600" height="400"></iframe>',
                                                   content_type="text/html"))
        page.goto(site["url"].replace("/f", "/outer"))
        page.frames[1].wait_for_selector("#go")

        def act(shown):
            shown.frames[1].locator("#go").click()
            shown.wait_for_timeout(2000)

        assert handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: True,
                                  at_window=act) == handover.SENT


def test_a_form_at_an_address_that_may_not_be_armed_gets_no_button(site, tmp_path):
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.goto(site["url"])
        said = handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: False, at_window=mouse)
    assert said == handover.NOT_SENT and site["posts"] == 0


@pytest.mark.parametrize("reason", ["stopped by the person (Ctrl+C)", "you closed the window"])
def test_a_run_the_person_stopped_opens_no_window(reason):
    assert not handover.may_open_window("needs_person", reason)


def test_two_jobs_on_one_page_of_a_system_are_two_jobs():
    first = handover.job_key("https://boards.greenhouse.io/embed/job_app?for=acme&token=1")
    assert first != handover.job_key("https://boards.greenhouse.io/embed/job_app?for=acme&token=2")
    assert handover.job_key("https://a.test/j?gh_jid=7&utm_source=x") == handover.job_key("https://a.test/j?gh_jid=7")


def test_a_later_doubt_never_takes_sent_back_and_nothing_pressed_leaves_no_mark(tmp_path):
    database = tmp_path / "h.db"
    store.mark_sent(database, "a", "cannot tell", "seen")  # written before the button can send
    store.restore_sent(database, "a", None)
    assert store.sent(database, "a") is None
    store.mark_sent(database, "a", "sent", "seen")
    store.mark_sent(database, "a", "cannot tell", "seen")
    assert store.sent(database, "a")["state"] == "sent"


def test_the_record_of_a_killed_window_stays(tmp_path, monkeypatch):
    """H15: what stands in the database before arming is what a killed app finds again."""
    from types import SimpleNamespace

    def killed(*args, **kwargs):
        raise SystemExit

    monkeypatch.setattr(handover, "hand_over", killed)
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "r1.jsonl").write_text("", encoding="utf-8")
    args = SimpleNamespace(home=str(tmp_path), url="http://127.0.0.1:1/j", runs=str(tmp_path / "runs"), profile="p")
    with pytest.raises(SystemExit):
        agent.send_from(None, args, {"run_id": "r1"}, "t", True)
    assert store.sent(tmp_path / "hireloop.db", handover.job_key(args.url))["state"] == "cannot tell"
