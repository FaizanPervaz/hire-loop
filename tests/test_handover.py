"""The person sends it themselves (ini-51r.42): only a real hand, our own hand shut, "sent" only when seen."""

import base64
import hashlib
import inspect
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hireloop import agent, cli, handover, store
from hireloop.browser import SUBMIT_BARRIER, open_page, send_barrier
from hireloop.app import home
from hireloop.controls import Controls, SubmitRefused
from tests.test_app import app, call  # noqa: F401  (fixtures)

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
    assert window(site, tmp_path, [mouse, mouse]) == handover.CANNOT_TELL
    assert site["posts"] == 2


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
        page = SimpleNamespace(context=SimpleNamespace(set_offline=lambda offline: None))
        agent.send_from(page, args, {"run_id": "r1"}, "t", True)
    assert store.sent(tmp_path / "hireloop.db", handover.job_key(args.url))["state"] == "cannot tell"


# arch's first read (X1 to X6).
def test_a_send_by_the_pages_own_fetch_on_enter_is_never_not_sent(site, tmp_path):
    site["page"] = form(script="document.getElementById('n').onkeydown = async e => { if (e.key !== 'Enter') return; "
                               "e.preventDefault(); const a = await fetch('/posted', {method: 'POST', body: 'x'}); "
                               "document.body.innerHTML = await a.text(); }")
    said = window(site, tmp_path, lambda p: (p.locator("#n").press("Enter"), p.wait_for_timeout(1500)))
    assert site["posts"] == 1 and said == handover.CANNOT_TELL


def test_a_press_that_only_marked_a_missing_field(site, tmp_path):
    site["page"] = form(more='<input required name="m">')
    assert window(site, tmp_path, mouse) == handover.PRESSED and site["posts"] == 0


@pytest.mark.parametrize("ear_says, confirmed, stands", [
    (handover.CANNOT_TELL, True, False), (handover.CANNOT_TELL, False, False), (handover.NOT_SENT, False, True),
])
def test_with_no_hand_only_a_standing_form_and_silence_is_not_sent(ear_says, confirmed, stands):
    assert handover.Ear({"a.test"}).state(confirmed, stands) == ear_says


def test_the_sites_own_question_is_not_answered_for_the_person(site, tmp_path):
    site["page"] = form(script="document.forms[0].onsubmit = e => { if (!confirm('Really submit?')) e.preventDefault() }")

    def act(page):
        page.set_default_timeout(10000)  # a question nobody answers stands for ever: fail, never hang
        page.on("dialog", lambda dialog: dialog.accept())  # the person says yes
        mouse(page)

    assert window(site, tmp_path, act) == handover.SENT


def test_one_job_under_two_links_is_one_job():
    job = {"site_type": "greenhouse", "company": "acme", "job_id": "12"}
    assert handover.job_key("https://boards.greenhouse.io/acme/jobs/12", job) \
        == handover.job_key("https://job-boards.greenhouse.io/acme/jobs/12", job)
    assert handover.job_key("https://a.test/acme/12-34") == handover.job_key("https://a.test/acme/12-34/apply")


def test_the_persons_word_never_writes_over_what_was_seen_and_can_be_taken_back(tmp_path):
    database = tmp_path / "h.db"
    store.mark_sent(database, "a", "sent", "seen")
    store.mark_sent(database, "a", "sent", "you")
    assert store.sent(database, "a")["said_by"] == "seen"
    store.mark_sent(database, "b", "cannot tell", "seen")
    store.mark_sent(database, "b", "sent", "you")
    store.take_back_word(database, "b")
    assert store.sent(database, "b")["state"] == "cannot tell"
    store.mark_sent(database, "c", "sent", "you")
    store.take_back_word(database, "c")
    assert store.sent(database, "c") is None


def test_a_run_that_sends_stands_in_no_table_as_a_repeat(tmp_path):
    with open_page() as page:
        page.route("**/*", lambda r: r.fulfill(body=form(), content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "runs",
                        profile_path="profiles/test.json", no_ai=True, person=handover.Nobody(), send=True)
    path = tmp_path / "runs" / f"{end['run_id']}.jsonl"
    start = next(x for x in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if x["event"] == "run_start")
    assert start["agent"] == "learn-send"
    store.record(tmp_path / "h.db", path)
    assert store.open_db(tmp_path / "h.db").execute("SELECT count(*) FROM applications").fetchone()[0] == 0


def test_a_job_is_known_under_the_key_of_its_number_and_of_its_address(tmp_path):
    database = tmp_path / "h.db"
    link = "https://jobs.acme.test/careers/12"
    first = handover.job_keys(link, {"site_type": "jobs.acme.test", "company": None, "job_id": None})
    later = handover.job_keys(link, {"site_type": "greenhouse", "company": "acme", "job_id": "12"})
    assert len(later) == 2
    for key in first:
        store.mark_sent(database, key, "sent", "seen")
    assert store.sent_any(database, later)["state"] == "sent" and store.sent_any(database, ["other"]) is None


# Boundaries that need their own test before the mutation table.
def test_a_wrong_token_arms_nothing(site, tmp_path):
    with open_page(barrier=send_barrier(handover.new_token())) as page:
        page.goto(site["url"])
        page.evaluate("window.__hireloopArm('guessed')")
        mouse(page)
    assert site["posts"] == 0


def test_a_second_press_while_the_first_is_out_sends_nothing(site, tmp_path):
    site["page"] = fetching()
    out = []

    def first(page):
        page.route("**/posted", lambda route: out.append(route))  # never answered
        page.locator("#go").click()

    def second(page):
        page.locator("#go").click()  # at once after the first: no time for the loop to have looked
        page.wait_for_timeout(800)

    window(site, tmp_path, lambda page: (first(page), page.wait_for_timeout(100), second(page)))
    assert len(out) == 1


def test_after_sent_the_window_sends_no_more(site, tmp_path):
    site["page"] = fetching(then="document.body.innerHTML = await answer.text() + '<button id=again>More</button>'; "
                                 "again.onclick = () => fetch('/posted', {method: 'POST', body: 'y'})")

    def more(page):
        page.locator("#again").click()
        page.wait_for_timeout(800)

    assert window(site, tmp_path, [mouse, more]) == handover.SENT
    assert site["posts"] == 1


def test_a_next_document_that_may_not_be_armed_gets_no_button(site, tmp_path):
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.route("**/other", lambda r: r.fulfill(body=form(), content_type="text/html"))
        page.goto(site["url"])

        def act(shown):
            shown.goto(site["url"].replace("/f", "/other"))
            shown.wait_for_timeout(500)
            mouse(shown)

        handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: not url.endswith("/other"),
                           at_window=act)
    assert site["posts"] == 0


def card(app, link="https://jobs.example.test/1"):
    """A filled job's card, without a run behind it."""
    job = app.jobs.add(link, problem="made by hand")
    job |= {"state": "ready", "run_id": "none", "problem": None}
    return job


def own_person(app, fictional=False):
    home.save_profile(app.folder, home.new_profile(True) | {"fictional": fictional})


@pytest.mark.parametrize("case, words", [("made-up person", "Only your own profile"), ("open window", "Close the window"),
                                         ("sent before", "may have sent"), ("a run waits for the person", "not filled yet")])
def test_when_the_app_opens_no_window(app, case, words):
    own_person(app, fictional=case == "made-up person")
    job = card(app)
    if case == "open window":
        card(app, "https://jobs.example.test/2").update(state="working", send=True)
    if case == "a run waits for the person":
        job["state"] = "needs_you"
    if case == "sent before":
        store.mark_sent(app.folder / "hireloop.db", handover.job_key(job["link"]), "sent", "you")
    status, body, _ = call(app, f"/api/jobs/{job['id']}/send", "POST", {})
    assert status == 409 and words in body.decode("utf-8")
    assert not job.get("send")


# Four safeguards that a second one covered up (mutation table): each pinned by itself.
def test_after_sent_the_line_says_the_window_is_for_reading(site, tmp_path):
    """The barrier is shut for good, not only held for the half minute a send may take."""
    site["page"] = fetching(then="document.body.innerHTML = await answer.text() + '<button id=again>More</button>'")
    lines = []

    def more(page):
        page.locator("#again").click()
        lines.append(page.locator("#hireloop-line").inner_text())

    window(site, tmp_path, [mouse, more])
    assert lines == ["Sent. This window is for reading now."]


def test_a_forbidden_address_is_said_to_get_no_window(site, tmp_path):
    token = handover.new_token()
    with open_page(barrier=send_barrier(token)) as page:
        page.goto(site["url"])
        handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: False, at_window=mouse)
    said = (tmp_path / "r1" / "sending.jsonl").read_text(encoding="utf-8")
    assert '"no window"' in said and "handed over" not in said


def test_a_confirmation_without_an_answer_is_not_sent():
    assert handover.Ear({"a.test"}).state(True, False) == handover.CANNOT_TELL


def test_something_sent_to_the_form_without_a_hand_is_never_not_sent():
    ear = handover.Ear({"a.test"})
    ear.leaves("POST", "https://a.test/x", False)
    assert ear.state(False, True) == handover.CANNOT_TELL


def test_a_frame_on_a_socket_opened_before_the_hand_over_counts(tmp_path):
    """arch Z1, condition 3: nothing outside the page hears that socket any more."""
    frames = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            key = self.headers.get("Sec-WebSocket-Key")
            if key:
                accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
                self.send_response(101)
                for name, value in (("Upgrade", "websocket"), ("Connection", "Upgrade"),
                                    ("Sec-WebSocket-Accept", accept.decode())):
                    self.send_header(name, value)
                self.end_headers()
                frames.append(self.rfile.read(2))  # the first bytes of a frame
                self.close_connection = True
                return
            body = ('<form><input type="email"><button id="go" type="button">Submit application</button></form>'
                    "<script>const w = new WebSocket('ws://' + location.host + '/s'); "
                    "go.onclick = () => w.send('typed')</script>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        token = handover.new_token()
        with open_page(barrier=send_barrier(token)) as page:
            page.goto(f"http://127.0.0.1:{server.server_port}/f")
            page.wait_for_timeout(800)  # the socket is open before anything listens for new ones
            said = handover.hand_over(page, token, handover.Record(tmp_path, "r1"), lambda url: True, at_window=mouse)
    finally:
        server.shutdown()
        server.server_close()
    assert frames and said == handover.CANNOT_TELL


# arch Z2: through the command itself. The run cuts its own network once it has filled.
def command(site, tmp_path, monkeypatch, act):
    """``hireloop run <link> --home DIR --send``, a stand-in for the person's hand, no window shown."""
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person)
    real = agent.command

    def stand_in(args):
        args.at_window = act
        return real(args)

    monkeypatch.setattr(agent, "command", stand_in)
    cli.main(["run", site["url"], "--home", str(tmp_path), "--send"])


SEND_FORM = ('<title>Job at Acme</title><form method="post" action="/posted"><label for="first_name">First Name*</label>'
             '<input id="first_name" name="first_name" required><button id="go">Submit application</button></form>')


def test_from_the_run_itself_the_persons_press_really_sends(site, tmp_path, monkeypatch):
    site["page"] = SEND_FORM
    command(site, tmp_path, monkeypatch, mouse)
    said = next(tmp_path.glob("runs/*/sending.jsonl")).read_text(encoding="utf-8").splitlines()[-1]
    assert site["posts"] == 1 and json.loads(said)["state"] == handover.SENT


def test_a_page_with_a_check_gets_no_window_and_stays_offline(site, tmp_path, monkeypatch):
    """The line that takes the run online again is inside send_from, which is never reached then."""
    site["page"] = "<title>One moment</title><p>Are you a person?</p>"
    reached = []
    monkeypatch.setattr(agent, "send_from", lambda *args: reached.append(1))
    command(site, tmp_path, monkeypatch, mouse)
    assert reached == [] and site["posts"] == 0


@pytest.mark.parametrize("shut, expected", [(False, "abort"), (True, "fallback")])
def test_an_address_refused_while_filling_is_open_to_the_persons_press(shut, expected):
    from types import SimpleNamespace

    done = []
    route = SimpleNamespace(request=SimpleNamespace(method="POST", url="http://a.test/send?x=1"),
                            abort=lambda why: done.append("abort"), fallback=lambda: done.append("fallback"))
    run = SimpleNamespace(refused={("POST", "http://a.test/send")},
                          page=SimpleNamespace(context=SimpleNamespace(hireloop_shut=shut)))
    agent.Run.keep_refusing(run, route)
    assert done == [expected]


def test_the_window_names_what_is_left_and_the_send_run_calls_nothing(site, tmp_path, monkeypatch):
    """ini-51r.42 on H: the form is filled again with 0 AI calls; what stays empty is the person's, named."""
    site["page"] = SEND_FORM.replace('<button', '<label for="w">Which zorp do you like?*</label>'
                                     '<textarea id="w" name="w" required></textarea><button')
    called, line = [], []
    monkeypatch.setattr(agent.ai, "ask", lambda **call: called.append(call["purpose"]))
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: called.append("cv") or [])
    command(site, tmp_path, monkeypatch, lambda page: line.append(page.locator("#hireloop-line").inner_text()))
    assert called == [] and site["posts"] == 0
    assert line == ["Yours now: check it, then press the button yourself. Left for you: Which zorp do you like?"]


def test_the_send_run_asks_nobody_for_the_jobs_country(site, tmp_path, monkeypatch):
    """Nobody answering would read as "not sure", and empty a legal box the first fill had filled."""
    site["page"] = SEND_FORM.replace('<button', '<label for="v">Will you now or in the future require visa sponsorship?*'
                                     '</label><select id="v" name="v" required><option value="">Select</option>'
                                     '<option>Yes</option><option>No</option></select><button')
    asked = []
    monkeypatch.setattr(agent.Run, "ask_country", lambda run, job: asked.append(1) or job)
    command(site, tmp_path, monkeypatch, lambda page: None)
    assert asked == [] and next(tmp_path.glob("runs/*/sending.jsonl"))


def test_a_worked_out_text_that_changed_is_named_as_different(app):
    own_person(app)
    job = card(app)
    for run_id, text in (("a", "I built one."), ("b", "I built two.")):
        folder = app.folder / "runs" / run_id
        folder.mkdir(parents=True)
        (folder / "drafts.json").write_text(json.dumps({"why|0": {"text": text}}), encoding="utf-8")
    (app.folder / "runs" / "b.jsonl").write_text(json.dumps({"event": "run_end"}) + "\n", encoding="utf-8")
    written = [{"label": "Why us?", "at": "why|0"}]
    job |= {"run_id": "b", "send": True, "earlier": [{"run_id": "a", "filled": [], "written": written}]}
    assert app.sending(job, {"filled": [], "written": written})["differs"] == ["Why us?"]
