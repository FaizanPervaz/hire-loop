"""A run that ended is shown as ended within a few seconds, whatever the open page missed on the way."""

import threading

import pytest

from hireloop import people
from hireloop.app import home, jobs, server
from hireloop.browser import open_page

ENDED = "The run ended before it wrote anything."


@pytest.fixture
def app(tmp_path):
    """The app as a person gets it: the door, nobody chosen yet."""
    door = server.Door(home.resolve(str(tmp_path / "home")), True)
    served = server.serve(door)
    threading.Thread(target=served.serve_forever, daemon=True).start()
    door.url = f"http://127.0.0.1:{served.server_port}"
    yield door
    served.shutdown()
    served.server_close()


@pytest.fixture
def running(monkeypatch):
    """One job that works until ``running.done`` is set."""
    monkeypatch.setattr(jobs, "link_problem", lambda link, test_person: None)

    class Run:
        done = False

        def __init__(self, *args, **kwargs):
            pass

        def poll(self):
            return 0 if Run.done else None

    return Run


def working(page, app, running):
    """A person with saved details chooses their name on the first screen; their one card is at work."""
    ident = people.add(app.root, "Robin")["id"]
    home.save_profile(people.folder(app.root, ident),
                      home.apply(home.new_profile(True) | {"id": ident}, {"facts.first_name": "Robin"}))
    page.goto(f"{app.url}/#{app.token}")
    page.get_by_role("button", name="Robin").click()
    page.get_by_placeholder("Paste job links, one per line").fill("https://jobs.example.test/1")
    app.app.jobs.start = running
    with page.expect_request("**/api/jobs") as asked:
        page.get_by_role("button", name="Fill these applications").click()
    assert asked.value.headers["x-person"] == ident  # the page speaks as the chosen person
    page.locator(".card").get_by_text("Opening the page").wait_for()


def ends_and_is_seen(page, running):
    running.done = True
    page.locator(".card").get_by_text(ENDED).wait_for(timeout=20000)


@pytest.mark.parametrize("fault", ["error", "lost", "silent", "not json"])
def test_one_request_that_fails_does_not_stop_the_page_asking(app, running, fault):
    hit = []

    def break_one(route):
        if hit:
            return route.fallback()
        hit.append(fault)
        if fault == "error":
            route.fulfill(status=500, content_type="application/json", body='{"error": "no"}')
        elif fault == "lost":
            route.abort()
        elif fault == "not json":
            route.fulfill(content_type="text/html", body="<p>gone</p>")
        # "silent": the request is never answered

    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", break_one)
        page.wait_for_timeout(1500)
        assert hit
        ends_and_is_seen(page, running)


def test_a_card_that_cannot_be_drawn_once_is_drawn_the_next_time(app, running):
    hit = []

    def spoil_one(route):
        if hit:
            return route.fallback()
        hit.append(1)
        answer = route.fetch()
        jobs_now = answer.json()
        jobs_now[0]["filled"] = None  # drawing this throws
        jobs_now[0]["state"] = "could_not"
        route.fulfill(response=answer, json=jobs_now)

    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", spoil_one)
        page.wait_for_timeout(1500)
        assert hit
        ends_and_is_seen(page, running)


def test_a_tab_that_slept_catches_up(app, running):
    with open_page() as page:
        working(page, app, running)
        page.clock.install()
        page.clock.fast_forward("20:00")
        page.clock.resume()
        ends_and_is_seen(page, running)


def test_opening_the_screen_again_while_an_answer_is_on_the_way_leaves_one_live_card(app, running):
    held = []

    def hold_one(route):
        if held:
            return route.fallback()
        held.append(route)

    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", hold_one)
        page.wait_for_timeout(1500)
        # The menu's own button says "Apply", which the test browser's Submit barrier swallows: the screen is opened
        # again as that button does it.
        page.evaluate("() => { show('apply'); }")
        page.wait_for_timeout(500)
        held[0].fallback()  # the old screen's answer arrives after the new screen stands
        page.wait_for_timeout(500)
        assert len(held) == 1 and page.locator(".card").count() == 1
        ends_and_is_seen(page, running)


GONE = "The app is not answering. Is its start window still open? If not, start it again and use the page it opens."


def test_when_the_app_is_gone_the_page_says_so_asks_seldom_and_goes_on_when_it_is_back(app, running):
    asked, away = [], [True]

    def lose(route):
        asked.append(1)
        return route.abort() if away[0] else route.fallback()

    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", lose)
        page.get_by_text(GONE).wait_for(timeout=15000)
        before = len(asked)
        page.wait_for_timeout(9000)
        assert len(asked) - before <= 2, "asked every 5 seconds, not every second"
        away[0], running.done = False, True
        page.locator(".card").get_by_text(ENDED).wait_for(timeout=20000)
        assert page.locator("#message").inner_text() == ""


def test_the_first_answer_takes_away_that_message_and_no_other(app, running):
    lost = []

    def lose_three(route):
        if len(lost) < 3:
            lost.append(1)
            return route.abort()
        return route.fallback()

    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", lose_three)
        page.get_by_text(GONE).wait_for(timeout=15000)
        page.get_by_role("button", name="Fill these applications").click()  # no link: its own message
        page.get_by_text("Paste at least one job link.").wait_for()
        page.wait_for_timeout(7000)
        assert page.locator("#message").inner_text() == "Paste at least one job link."


def test_an_answer_with_an_error_is_not_an_app_that_is_gone(app, running):
    with open_page() as page:
        working(page, app, running)
        page.route("**/api/jobs", lambda route: route.fulfill(
            status=403, content_type="application/json", body='{"error": "Open the app again."}'))
        page.get_by_text("Open the app again.").wait_for()
        page.wait_for_timeout(5000)
        assert page.locator("#message").inner_text() == "Open the app again."
