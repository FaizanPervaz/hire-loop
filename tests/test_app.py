"""The local app: only this PC and this window, the private folder, and the way through the screens."""

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from hireloop import agent, cv
from tests.test_agent import page  # noqa: F401  (fixture)
from hireloop.app import home, jobs, server
from hireloop.browser import open_page


@pytest.fixture
def app(tmp_path):
    made = server.App(tmp_path / "home" if (tmp_path / "home").mkdir() is None else tmp_path, True)
    running = server.serve(made)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    made.url = f"http://127.0.0.1:{running.server_port}"
    yield made
    running.shutdown()
    running.server_close()


def call(app, path, method="GET", body=None, token=True, **headers):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    request = urllib.request.Request(app.url + path, data=data, method=method,
                                     headers=({"X-Token": app.token} if token else {}) | headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read(), reply.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def test_only_this_window_on_this_pc_is_answered(app):
    assert call(app, "/api/state")[0] == 200
    assert call(app, "/api/state", token=False)[0] == 403
    assert call(app, "/api/state", **{"X-Token": "wrong"})[0] == 403
    assert call(app, "/api/state", Host="evil.example:80")[0] == 403
    assert call(app, "/api/state", Origin="https://evil.example")[0] == 403
    status, _, headers = call(app, "/", token=False)
    assert status == 200 and "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Access-Control-Allow-Origin"] is None
    assert call(app, "/api/nothing")[0] == 404 and call(app, "/../server.py", token=False)[0] == 404


def test_a_refused_value_is_named_by_field_and_not_repeated(app):
    status, body, _ = call(app, "/api/profile", "PUT", {"changes": {"facts.years_experience": "SECRET-7", "facts.city": "X"}})
    assert status == 200 and b"SECRET" not in body and b"facts.years_experience" in body
    assert json.loads(call(app, "/api/profile")[1])["values"] == {"facts.city": "X"}  # the good one is kept
    assert call(app, "/api/profile", "PUT", {"changes": {"facts.nonsense": "1"}})[0] == 400


def test_not_answered_is_never_stored_as_no(app):
    changes = {"facts.city": "Austin", "work_status.US.authorized": True, "facts.government_official": None}
    assert call(app, "/api/profile", "PUT", {"changes": changes})[0] == 200
    values = json.loads(call(app, "/api/profile")[1])["values"]
    assert values == {"facts.city": "Austin", "work_status.US.authorized": True}
    assert "facts.government_official" in json.loads(call(app, "/api/state")[1])["missing"]


def test_the_private_folder_is_refused_inside_git(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(SystemExit):
        home.resolve(str(tmp_path / "inside"))


@pytest.mark.parametrize("link", ["http://example.com/x", "https://127.0.0.1/x", "https://10.0.0.5/x", "file:///c:/x"])
def test_a_real_persons_links_are_https_and_public(link):
    assert jobs.link_problem(link, test_person=False)


FORM = """<title>Job Application for Engineer at Acme</title><form>
<label for="first_name">First Name*</label><input id="first_name" required>
<label for="email">Email*</label><input id="email" type="email" required>
<label for="q">Zorp preference*</label><input id="q" required>
<button type="submit">Submit application</button></form>"""


class Threaded:
    """The agent in a thread of this process, so the AI can be stood in for."""

    def __init__(self, app, link, lent=False):
        def work():
            with open_page() as page:
                page.route("https://jobs.example.test/**", lambda r: r.fulfill(body=FORM, content_type="text/html"))
                agent.run(page, link, cache_dir=app.folder / "cache", runs_dir=app.folder / "runs",
                          profile_path=app.folder / "profile.json", private=True, lent=lent)

        self.thread = threading.Thread(target=work)
        self.thread.start()

    def poll(self):
        return None if self.thread.is_alive() else 0

    def terminate(self):
        pass


@pytest.fixture
def screen(app):
    """The address the screen is opened at: the same app behind the door, with its person chosen."""
    door = server.Door(app.folder, True)
    app.person, door.app, app.token = "p-000000000000", app, door.token
    running = server.serve(door)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{running.server_port}/#{door.token}"
    running.shutdown()
    running.server_close()


def test_from_cv_to_a_filled_form_in_the_browser(app, screen, monkeypatch, tmp_path):
    def read(path, log, **kwargs):
        return {"found": [{"path": "facts.first_name", "value": "Robin", "quote": "Robin Example"},
                          {"path": "facts.email", "value": "robin@example.com", "quote": "robin@example.com"},
                          {"path": "skills", "value": ["R", "Excel"], "quote": "R, Excel"}],
                "dropped": 0}

    def ask(**kwargs):
        count = kwargs["prompt"].count('"n":')
        return {"answers": [{"n": n, "meaning": {"meaning": "unknown"}, "options": {}} for n in range(count)]}

    monkeypatch.setattr(cv, "read", read)
    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(jobs, "link_problem", lambda link, test_person: None)
    app.jobs.start = lambda link, **told: Threaded(app, link, **told)
    pdf = tmp_path / "cv.pdf"
    pdf.write_bytes(b"%PDF-1.4 invented")
    with open_page() as page:
        page.goto(screen)
        page.locator("input[type=file]").set_input_files(pdf)
        page.get_by_role("button", name="Read my CV").click()
        page.get_by_role("button", name="Next: check your details").click()
        page.get_by_text("From your CV: “Robin Example”").wait_for()
        screen = page.locator("main").inner_text()
        assert "null" not in screen and "undefined" not in screen
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_placeholder("Paste job links, one per line").fill("https://jobs.example.test/acme/1")
        page.get_by_text("Your details and your CV go to jobs.example.test while the form is filled.").wait_for()
        page.get_by_role("button", name="Fill these applications").click()
        page.get_by_text("Filled for you:").wait_for(timeout=60000)
        card = page.locator(".card")
        assert "Zorp preference" in card.inner_text()
        page.get_by_text("Filled: ").click()  # the rest is folded
        assert "Robin" in card.inner_text()
        assert "The application was not submitted" in card.inner_text()
        assert "Left empty" in card.inner_text() and "Still needed" not in card.inner_text()
        assert not page.locator("details", has_text="Add an answer, if you like").locator(".row input[type=text]").is_visible()  # nothing is asked
        page.get_by_text("Change a filled value").click()
        first = page.locator("details", has_text="Change a filled value").locator(".row input[type=text]").first
        assert first.input_value() == "Robin"
        first.fill("Rob")
        page.get_by_role("button", name="Save changes and run again").click()
        page.get_by_text("2 rounds").wait_for(timeout=60000)
        page.get_by_text("Filled for you:").wait_for(timeout=60000)
        assert "First time on this site" not in card.inner_text()  # the same job again is not the first time (E2E G)
        page.get_by_text("Filled for you:").wait_for(timeout=60000)
        page.get_by_text("Filled: ").click()
        assert "Rob" in card.inner_text() and "Robin" not in card.locator("table").last.inner_text()
        page.get_by_text("Add an answer, if you like").click()
        page.locator("details", has_text="Add an answer, if you like").locator(".row input[type=text]").fill("Quux")
        page.get_by_role("button", name="Save and run again").click()
        page.get_by_text("Filled and ready for you to check").wait_for(timeout=60000)
        assert page.locator(".card").count() == 1 and "3 rounds" in page.locator(".card").inner_text()
        for _ in range(100):  # the screen reads the log a moment before the job is recorded
            if app.jobs.items[0]["state"] == "ready":
                break
            time.sleep(0.1)
        page.get_by_role("button", name="4. Results").click()
        page.get_by_text("How we applied here").wait_for()
        results = page.locator("main").inner_text()
        assert "filled" in results and "could not finish" not in results
    time.sleep(0.2)
    saved = json.loads((app.folder / "profile.json").read_text(encoding="utf-8"))
    assert [s["name"] for s in saved["skills"]] == ["R", "Excel"] and saved["skills"][0]["years"] is None
    assert saved["facts"]["first_name"] == "Rob"  # the change at the end is kept for all jobs
    database = (app.folder / "hireloop.db").read_bytes()
    assert b"robin@example.com" not in database


def test_delete_everything_removes_only_our_own_files(tmp_path):
    folder = home.resolve(str(tmp_path / "private"))
    (folder / "profile.json").write_text("{}", encoding="utf-8")
    (folder / "runs").mkdir()
    (folder / "holiday.jpg").write_bytes(b"x")
    (folder / "documents").mkdir()
    home.delete_everything(folder)
    assert sorted(p.name for p in folder.iterdir()) == [home.MARK, "documents", "holiday.jpg"]


def test_a_folder_with_other_files_is_refused(tmp_path):
    (tmp_path / "holiday.jpg").write_bytes(b"x")
    with pytest.raises(SystemExit):
        home.resolve(str(tmp_path))
    assert [p.name for p in tmp_path.iterdir()] == ["holiday.jpg"]


def question(path, polarity="positive"):
    return {"path": path, "polarity": polarity}


@pytest.mark.parametrize("path, polarity, value, saved", [
    ("facts.noncompete", "positive", "maybe", None),
    ("facts.noncompete", "positive", "yes, since 2020", None),
    ("facts.noncompete", "positive", "Yes", True),
    ("facts.noncompete", "negative", "Yes", False),
    ("facts.noncompete", None, "Yes", None),
    ("facts.city", "positive", "Yes", None),
    ("facts.prior_employers", "positive", "Yes", ["Old Co", "Acme"]),
    ("facts.prior_employers", "positive", "No", ["Old Co"]),
    ("facts.years_experience", None, "lots", None),
])
def test_a_typed_answer_states_no_more_than_was_said(app, path, polarity, value, saved):
    if path == "facts.prior_employers":
        app.put_profile({path: ["Old Co"]})
    app._keep_in_profile(question(path, polarity), value,
                         {"job": {"company_name": "Acme", "company": "acme"}, "answer_key": "acme.test|acme"})
    assert home.values(app.profile()).get(path) == saved


def test_a_waiting_job_that_is_stopped_never_starts(app):
    started = []
    app.jobs.start = lambda link: started.append(link)
    app.jobs.items.append({"id": "j9", "link": "x", "host": "x", "problem": None, "state": "waiting",
                           "run_id": None, "stop": False})
    app.jobs.stop(app.jobs.items[0])
    time.sleep(1.2)
    assert app.jobs.items[0]["state"] == "stopped" and not started


def test_a_test_person_may_use_this_pc_but_not_the_network():
    assert jobs.link_problem("http://127.0.0.1:8790/", test_person=True) is None
    assert jobs.link_problem("https://192.168.1.1/x", test_person=True)


def test_a_real_profile_is_refused_inside_a_coding_session(tmp_path, monkeypatch):
    from hireloop import profile

    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": False}), encoding="utf-8")
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(ValueError):
        profile.load_real(path)


def test_an_empty_company_list_confirmed_complete_is_answered():
    profile = home.apply(home.new_profile(True), {"facts.prior_employers_complete": True})
    wanted = home.missing(profile)
    assert "facts.prior_employers" not in wanted and "facts.interviewed_companies" in wanted


def test_a_required_field_that_would_not_fill_is_listed_for_the_person():
    from hireloop.app import view

    step = {"event": "step", "target": "city", "method": "set_value"}
    lines = [step | {"kind": "fill", "ok": True, "target": "name", "detail": {"label": "Name", "actual": "R"}},
             step | {"kind": "fill", "ok": False, "detail": {"label": "Where do you live?", "required": True}},
             {"event": "run_end", "outcome": "failed", "reason": "checks failed: ok, required_filled"}]
    shown = view.summary(lines)
    assert shown["state"] == "open" and [q["label"] for q in shown["open"]] == ["Where do you live?"]


@pytest.mark.parametrize("name", ["runs", "cache", "pages"])
def test_somebody_elses_folder_named_like_ours_is_refused(tmp_path, name):
    (tmp_path / name).mkdir()
    with pytest.raises(SystemExit):
        home.resolve(str(tmp_path))
    assert (tmp_path / name).exists()


@pytest.mark.parametrize("first, second, saving", [
    ("needs_person", "ready", None), ("ready", "needs_person", None), ("ready", "ready", 90.0),
    ("ready", "ready-dearer", -50.0),
])
def test_a_saving_is_counted_only_when_both_runs_finished(tmp_path, first, second, saving):
    from hireloop import store
    from hireloop.runlog import RunLog

    database = tmp_path / "db"
    for n, outcome in enumerate((first, second)):
        log = RunLog(tmp_path / "runs", site="greenhouse", company="acme")
        log.write("run_start", agent="learn", url=f"u{n}", job={"site_type": "greenhouse"}, cache_version=0)
        tokens = 100 if n == 0 else 150 if outcome == "ready-dearer" else 10
        log.write("ai_call", input_tokens=tokens, cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
                  tokens_known=True, list_cost_usd=0.0)
        log.end(outcome="ready" if outcome.startswith("ready") else outcome)
        store.record(database, log.path)
        time.sleep(0.01)
    assert store.applications(database)[-1]["saving"] == saving


def run_lines(outcome, label="I consent to the processing of my data at Acme.", last_page=True):
    return [{"event": "step", "kind": "answer", "target": "box", "method": "skip", "ok": False,
             "detail": {"label": label, "required": True, "options": []}},
            {"event": "run_end", "outcome": outcome, "reason": "x", "success": {"last_page": last_page}}]


def test_a_consent_is_the_persons_own_decision_and_is_said_so():
    from hireloop.app import view

    shown = view.summary(run_lines("needs_person", last_page=False))
    assert shown["open"][0]["keeps"] == "agreement" and shown["more_pages"]


def test_agreeing_once_ticks_the_same_text_and_not_a_changed_one(page, tmp_path, monkeypatch):
    path = tmp_path / "profile.json"
    text = "I consent to the collection of my data by Acme for this application."
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "facts": {}, "work_status": {},
                                "consents": {}, "answer_book": {},
                                "agreed": {"i consent to the collection of my data by {company} for this application"
                                           "|jobs.example.test|acme": "2026-01-05"}}), encoding="utf-8")

    def never(**kwargs):
        raise AssertionError("asked the AI")

    monkeypatch.setattr(agent.ai, "ask", never)
    for label, ticked in ((text, True), (text.replace("this application", "any application"), False)):
        posted = ('<script type="application/ld+json">{"@type":"JobPosting","title":"Job at Acme",'
                  '"hiringOrganization":{"name":"Acme"}}</script>')  # the page names the company
        body = f"""<title>Job at Acme</title>{posted}<form><label><input type="checkbox" id="c" required> {label}</label>
          <button type="submit">Submit application</button></form>"""
        page.unroute("**/*")
        page.route("**/*", lambda r, _request, b=body: r.fulfill(body=b, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/j", cache_dir=tmp_path / f"c{ticked}",
                        runs_dir=tmp_path / "runs", profile_path=path, no_ai=True)
        assert page.locator("#c").is_checked() is ticked
        assert (end["outcome"] == "ready") is ticked


def test_a_form_on_another_site_is_asked_about_and_then_allowed(app, monkeypatch):
    from hireloop.app import view

    end = {"event": "run_end", "outcome": "needs_person", "reason": "the form is on another site: forms.other.test"}
    shown = view.summary([end])
    assert shown["other_site"] == "forms.other.test" and shown["state"] == "open"
    assert view.summary([end | {"reason": "the form is on another site: a b<c>"}])["other_site"] is None

    started = []

    class Done:
        def __init__(self, *args):
            started.append(args)

        def poll(self):
            return 0

    app.jobs.start = Done
    job = app.jobs.add("https://jobs.example.test/1")
    time.sleep(0.5)
    monkeypatch.setattr(app.jobs, "lines", lambda j: [end])
    app.allow(job["id"])
    time.sleep(1.5)
    assert started[-1] == ("https://jobs.example.test/1", ("forms.other.test",))


def test_a_privacy_question_given_as_yes_and_no_is_an_agreement_and_a_work_question_is_not():
    from hireloop.app import view

    privacy = ("I have read, understand and accept the content of Acme's privacy notice and consent to the processing "
               "of my data as part of this application")
    assert view.keeps(privacy, "k", None, ["Yes", "No"])[0] == "agreement"
    for label in ("Do you confirm that you are authorised to work in the UK?",
                  "I understand the role is on site. Are you able to attend?"):
        assert view.keeps(label, "k", None, ["Yes", "No"])[0] != "agreement", label
    assert view.keeps(privacy, "k", None, ["Email", "Phone"])[0] != "agreement"


def test_bonus_if_is_not_about_pay():
    from hireloop.text import wording_may_be_saved

    assert wording_may_be_saved("Have you built production websites? (Bonus if this includes marketing sites)", "")
    assert wording_may_be_saved("Do you know Rust? Bonus points for async.", "")
    for place in ("Can you work on site?", "Are you happy at our London site?", "Which sites can you travel to?"):
        assert not wording_may_be_saved(place, ""), place
    for pay in ("What bonus do you expect?", "Is a signing bonus required?", "Current salary and bonus"):
        assert not wording_may_be_saved(pay, ""), pay


@pytest.mark.parametrize("path, given, stored", [
    ("facts.country_of_residence", "United States", "US"), ("facts.country_of_residence", "pk", "PK"),
    ("facts.country_of_residence", "Narnia", None), ("facts.citizenship", ["US", "Pakistan"], ["US", "PK"]),
    ("facts.citizenship", ["XX"], None), ("facts.email", "a@example.com", "a@example.com"),
    ("facts.email", "not an address", None), ("facts.phone", "+1 415 555 0132", "+1 415 555 0132"),
    ("facts.phone", "call me", None), ("facts.website", "example.com/me", "example.com/me"),
    ("facts.linkedin", "my linkedin", None), ("facts.github", "javascript:alert(1)", None),
    ("facts.graduation_year", 2021, "2021"), ("facts.graduation_year", 12, None),
])
def test_a_fixed_field_takes_only_a_value_of_its_kind(path, given, stored):
    empty = home.new_profile(True)
    if stored is None:
        with pytest.raises(home.Refused):
            home.apply(empty, {path: given})
    else:
        assert home.values(home.apply(empty, {path: given}))[path] == stored


@pytest.mark.parametrize("reason, said", [
    ("Error: Page.goto: net::ERR_NAME_NOT_RESOLVED at https://x", "this address could not be opened"),
    ("TimeoutError: Page.goto: Timeout 45000ms exceeded.", "did not answer in time"),
    ("no form fields found", "no application form"),
    ("KeyError: 'x'", "something went wrong"),
])
def test_a_failure_is_said_without_the_browsers_words(reason, said):
    from hireloop.app import view

    shown = view.summary([{"event": "run_end", "outcome": "failed", "reason": reason}])
    assert said in shown["now"] and "Page.goto" not in shown["now"] and "Error" not in shown["now"]


def test_the_same_link_is_not_run_twice_by_accident(app, monkeypatch):
    app.put_profile({"facts.city": "Austin"})
    monkeypatch.setattr(jobs, "link_problem", lambda link, test_person: None)
    app.jobs.start = lambda link: None
    first = app.add_jobs(["https://jobs.example.test/1", "https://jobs.example.test/1"])["jobs"]
    second = app.add_jobs(["https://jobs.example.test/1"])["jobs"]
    assert len(first) == 1 and second[0]["id"] is None and len(app.jobs.items) == 1
