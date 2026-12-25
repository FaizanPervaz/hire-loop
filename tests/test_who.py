"""Every screen says who is chosen, a deletion names that person, and switching is a new start (ini-51r.45)."""

import threading

import pytest

from hireloop import people
from hireloop.app import home, server
from hireloop.browser import open_page
from tests.test_people import call, profile

ARABIC = "علي رضا"


@pytest.fixture
def root(tmp_path):
    return home.resolve(str(tmp_path / "home"))


@pytest.fixture
def door(root):
    made = server.Door(root, True)
    made.server = server.serve(made)
    thread = threading.Thread(target=made.server.serve_forever, daemon=True)
    thread.start()
    made.thread, made.url = thread, f"http://127.0.0.1:{made.server.server_port}"
    yield made
    made.server.shutdown()
    made.server.server_close()


def person(root, name):
    ident = people.add(root, name)["id"]
    home.save_profile(people.folder(root, ident), profile(ident, "Quillby"))
    return ident


def opened(page, door, button):
    page.goto(f"{door.url}/#{door.token}")
    page.get_by_role("button", name=button).click()
    page.locator("#who").get_by_text(button.split()[0]).first.wait_for()


@pytest.mark.parametrize("name, first", [("Sam Example", "Sam"), ("<b>x</b>", "<b>x</b>"), ("N" * 80, "N" * 80),
                                         (ARABIC, ARABIC.split()[0])])
def test_the_header_names_the_person_and_the_tab_only_their_first_name(door, root, name, first):
    person(root, name)
    with open_page() as page:
        page.goto(f"{door.url}/#{door.token}")
        page.get_by_role("button", name=name, exact=True).click()
        page.locator("#who").get_by_text(name, exact=True).wait_for()
        assert page.title() == f"{first} - hireloop" and page.locator("#who b").count() == 0
        page.get_by_role("button", name=f"Fill these applications for {name}").wait_for()
        for screen in ("results", "profile", "cv"):
            page.evaluate(f"() => {{ show('{screen}'); }}")
            page.locator("#who").get_by_text(name, exact=True).wait_for()


def test_two_of_one_name_are_told_apart_and_a_changed_name_is_right_at_once(door, root):
    person(root, "Sam")
    person(root, "Sam")
    with open_page() as page:
        opened(page, door, "number 2")
        assert "number 2" in page.locator("#who").inner_text() and "number 2" in page.title()
        listed = people.load(root)
        listed[1]["name"] = "Robin Example"
        people._write(root / people.LIST, {"schema": 1, "people": listed})
        page.evaluate("() => { show('results'); }")
        page.locator("#who").get_by_text("Robin Example", exact=True).wait_for()


@pytest.mark.parametrize("sent", [{}, {"name": ""}, {"name": "Pat"}, {"name": "Sam", "id": "other"}, {"name": "Sam", "id": None}])
def test_the_server_deletes_only_for_the_chosen_persons_own_id_and_name(door, root, sent):
    mine, other = person(root, "Sam"), person(root, "Pat")
    door.choose(mine)
    body = {"confirm": "delete", "id": mine} | sent
    body["id"] = other if body["id"] == "other" else body["id"]
    assert call(door, "/api/everything", "DELETE", body, person=mine)[0] == 400
    assert people.folder(root, mine).exists() and door.app is not None


@pytest.mark.parametrize("second", ["Pat", "Sam"])
def test_the_other_persons_own_id_and_name_delete_nobody(door, root, second):
    mine, other = person(root, "Sam"), person(root, second)
    door.choose(mine)
    body = {"confirm": "delete", "id": other, "name": second}
    assert call(door, "/api/everything", "DELETE", body, person=mine)[0] == 400
    assert people.folder(root, mine).exists() and people.folder(root, other).exists() and door.app is not None


def test_a_request_that_saves_nothing_typed_does_not_count_as_saved(door, root):
    mine = person(root, "Sam")
    door.choose(mine)
    door.app.upload = lambda body: None
    with open_page() as page:
        page.goto(f"{door.url}/#{door.token}")
        page.locator("#who").get_by_text("Sam", exact=True).wait_for()
        page.get_by_placeholder("Paste job links, one per line").fill("https://jobs.example.test/1")
        page.evaluate("() => api('POST', 'cv', new Blob(['%PDF-1.4']), true)")
        page.get_by_role("button", name="Switch person").click()
        page.get_by_text("not saved").wait_for()
        assert door.app is not None


def test_case_and_spaces_do_not_matter_and_a_person_without_a_name_types_delete(door, root):
    mine = person(root, "Sam")
    listed = people.load(root)
    listed[0]["name"] = ""
    people._write(root / people.LIST, {"schema": 1, "people": listed})
    door.choose(mine)
    assert door.who()["name"] == "New person"
    assert call(door, "/api/everything", "DELETE", {"confirm": "delete", "id": mine, "name": " DELETE "},
                person=mine)[0] == 200


def test_on_the_screen_delete_says_whose_and_asks_for_the_name(door, root):
    mine = person(root, "Sam")
    person(root, "Pat")
    door.choose(mine)
    with open_page() as page:
        page.goto(f"{door.url}/#{door.token}")
        page.locator("#who").get_by_text("Sam", exact=True).wait_for()
        page.evaluate("() => { show('profile'); }")
        page.get_by_text("This deletes the data of Sam:").wait_for()
        page.get_by_text("Pat stays.").wait_for()
        page.get_by_role("button", name="Delete Sam's data").click()
        page.get_by_text("Nothing was deleted").wait_for()
        page.get_by_placeholder("Type Sam to delete").fill("sam ")
        page.get_by_role("button", name="Delete Sam's data").click()
        page.get_by_role("heading", name="Deleted").wait_for()
    assert not (root / people.PEOPLE / mine).exists()


def test_switching_waits_for_typed_answers_and_then_no_window_goes_on_for_the_old_person(door, root):
    mine = person(root, "Sam")
    door.choose(mine)
    with open_page() as page:
        second = page.context.new_page()
        for window in (page, second):
            window.goto(f"{door.url}/#{door.token}")
            window.locator("#who").get_by_text("Sam", exact=True).wait_for()
        box = page.get_by_placeholder("Paste job links, one per line")
        box.fill("https://jobs.example.test/1")
        page.get_by_role("button", name="Switch person").click()
        page.get_by_text("not saved").wait_for()
        assert door.app is not None
        box.fill("")
        page.evaluate("() => { show('apply'); }")
        page.get_by_role("button", name="Switch person").click()
        page.get_by_text("starting again").wait_for()
        door.thread.join(timeout=10)
        assert not door.thread.is_alive() and door.app is None and door.again
        door.server.server_close()
        second.get_by_text("The app is not answering").wait_for(timeout=20000)


def test_no_switch_while_a_job_runs(door, root):
    mine = person(root, "Sam")
    door.choose(mine)
    door.app.jobs.items.append({"id": "1", "state": "working"})
    assert call(door, "/api/people/switch", "POST", {}, person=mine)[0] == 409
    assert door.app is not None
    door.app.jobs.items.clear()


def test_the_start_file_starts_the_app_again_after_a_switch():
    text = (server.STATIC.parents[2] / "start-app.cmd").read_text(encoding="utf-8")
    assert f"if %errorlevel% equ {server.RESTART} goto run" in text and "\n:run\n" in text.replace("\r\n", "\n")
