"""Several people in one folder: nothing of one reaches another, and nobody is ever assumed."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from hireloop import cli, people, shared
from hireloop.app import home, server
from hireloop.browser import open_page

LENT_KEYS = {"why|run": "x", "why|*run": "y", "why|host|Acme": "kept"}


@pytest.fixture
def root(tmp_path):
    return people.resolve_root(str(tmp_path / "root"))


def profile(ident, marker, **more):
    return home.new_profile(True, ident) | {"facts": {"city": marker}} | more


def two(root):
    made = []
    for marker in ("Quillby", "Mossgate"):
        person = people.add(root, "Sam")
        folder = people.folder(root, person["id"])
        home.save_profile(folder, profile(person["id"], marker))
        (folder / "profile.answers.json").write_text(
            json.dumps({"schema": 1, "profile_id": person["id"], "answers": {"q|Acme": marker}}), encoding="utf-8")
        made.append((person["id"], folder, marker))
    return made


def test_two_people_of_one_name_have_two_ids_and_folders(root):
    (a, first, _), (b, second, _) = two(root)
    assert a != b and first != second


@pytest.mark.parametrize("ident", [None, "", "me", "p-000000000000", "../..", "p-000000000000/.."])
def test_a_missing_or_unknown_person_is_refused_and_nothing_is_made(root, ident):
    two(root)
    before = sorted(root.rglob("*"))
    with pytest.raises(people.PeopleError):
        people.folder(root, ident)
    assert sorted(root.rglob("*")) == before


@pytest.mark.parametrize("given", [[], ["--person", "p-000000000000"], ["--person", "me"]])
def test_the_command_line_never_falls_back_to_a_person(root, given, monkeypatch):
    two(root)
    monkeypatch.setattr("hireloop.agent.command", lambda args: pytest.fail("a run started"))
    assert cli.main(["run", "https://x.test/j", "--home", str(root), *given]) == 3


def test_the_command_line_uses_the_named_persons_folder(root, monkeypatch):
    (_, (b, folder, _)) = two(root)
    seen = {}
    monkeypatch.setattr("hireloop.agent.command", lambda args: seen.update(vars(args)) or 0)
    assert cli.main(["run", "https://x.test/j", "--home", str(root), "--person", b]) == 0
    assert seen["profile"] == str(folder / "profile.json") and seen["cache"] == str(folder / "cache")
    assert seen["shared"] == str(root / people.SHARED)


def test_deleting_a_person_leaves_no_mark_of_theirs_and_the_other_untouched(root):
    (a, first, marker), (_, second, _) = two(root)
    (first / "runs").mkdir()
    (first / "runs" / f"20260101-greenhouse-{marker}.jsonl").write_text(marker, encoding="utf-8")
    before = {p: p.read_bytes() for p in second.rglob("*") if p.is_file()}
    people.delete(root, a)
    assert {p: p.read_bytes() for p in second.rglob("*") if p.is_file()} == before
    for path in root.rglob("*"):
        assert marker.lower() not in path.name.lower(), path
        assert path.is_dir() or marker.encode() not in path.read_bytes(), path
    assert a not in [p["id"] for p in people.load(root)]


def test_a_delete_that_was_cut_short_is_finished_at_the_next_start(root):
    (a, first, _), _ = two(root)
    (root / people.DELETING).write_text(json.dumps({"id": a}), encoding="utf-8")
    people.finish_delete(root)
    assert not first.exists() and not (root / people.DELETING).exists()


def old_folder(root):
    """The folder as the one-person version leaves it."""
    home.resolve(str(root))
    home.save_profile(root, profile("me", "Quillby", answer_book=LENT_KEYS))
    (root / "profile.answers.json").write_text(json.dumps({"schema": 1, "profile_id": "me", "answers": {}}),
                                               encoding="utf-8")
    (root / "cv.pdf").write_bytes(b"%PDF")
    (root / "runs").mkdir()
    (root / "runs" / "r.jsonl").write_text("", encoding="utf-8")
    (root / "hireloop.db-journal").write_bytes(b"j")


def test_the_one_persons_data_becomes_the_first_person(root):
    old_folder(root)
    assert people.needs_move(root)
    ident = people.move(root, "Sam", lambda target: None)
    folder = people.folder(root, ident)
    saved = home.load_profile(folder)
    assert saved["id"] == ident and saved["answer_book"] == {"why|host|Acme": "kept"}
    assert saved["facts"]["resume"] == str(folder / "cv.pdf")
    assert json.loads((folder / "profile.answers.json").read_text(encoding="utf-8"))["profile_id"] == ident
    assert (folder / "runs" / "r.jsonl").exists() and (folder / "hireloop.db-journal").exists()
    assert not (root / home.MARK).exists() and not (root / "profile.json").exists()
    assert not people.needs_move(root)


def test_a_move_cut_short_goes_on_as_the_same_person(root):
    old_folder(root)

    def stop(target):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        people.move(root, "Sam", stop)
    assert people.load(root) == [] and people.needs_move(root)
    with pytest.raises(people.PeopleError):
        people.add(root, "Other")
    ident = people.move(root, "ignored", lambda target: None)
    assert [(p["id"], p["name"]) for p in people.load(root)] == [(ident, "Sam")]
    assert len(list((root / people.PEOPLE).iterdir())) == 1


def test_a_version_of_one_person_refuses_the_new_folder(root):
    old_folder(root)
    people.move(root, "Sam", lambda target: None)
    with pytest.raises(SystemExit):
        home.resolve(str(root))  # what the one-person version does at its start


def test_one_app_at_a_time_and_what_a_dead_one_left_does_not_stand_in_the_way(root):
    (root / people.LOCK).write_text(json.dumps({"pid": 999999999, "started": 1}), encoding="utf-8")
    hold = people.take(root)
    with pytest.raises(people.PeopleError):
        people.take(root)
    people.release(hold)
    people.release(people.take(root))


@pytest.fixture
def door(root):
    made = server.Door(root, True)
    running = server.serve(made)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    made.url = f"http://127.0.0.1:{running.server_port}"
    yield made
    running.shutdown()
    running.server_close()


def call(door, path, method="GET", body=None, person=None):
    headers = {"X-Token": door.token} | ({"X-Person": person} if person else {})
    request = urllib.request.Request(door.url + path, method=method, headers=headers,
                                     data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


ROUTES = ("/api/state", "/api/profile", "/api/jobs", "/api/results", "/api/portals", "/api/cv",
          "/api/jobs/j1/picture", "/api/runs/x/pages/1", "/api/applications/x")


def test_nothing_is_answered_before_somebody_is_chosen_or_without_the_same_person(door):
    (a, _, _), (b, _, _) = two(door.root)
    for route in ROUTES:
        assert call(door, route, person=a)[0] == 403, route
    assert call(door, "/api/people/choose", "POST", {"id": "p-000000000000"})[0] == 409
    assert call(door, "/api/people/choose", "POST", {"id": a})[0] == 200
    assert b"Quillby" in call(door, "/api/profile", person=a)[1]
    for route in ROUTES:
        assert call(door, route)[0] == 403 and call(door, route, person=b)[0] == 403, route
    assert call(door, "/api/people/choose", "POST", {"id": b})[0] == 409  # close and start again


def test_a_job_runs_as_the_chosen_person(door):
    (a, folder, _), _ = two(door.root)
    door.choose(a)
    assert door.app.folder == folder and door.app.jobs.whose == (door.root, a)


def test_a_real_person_is_not_opened_inside_a_coding_session(door, monkeypatch):
    (a, folder, _), _ = two(door.root)
    home.save_profile(folder, profile(a, "Quillby") | {"fictional": False})
    monkeypatch.setenv("CLAUDECODE", "1")
    assert call(door, "/api/people/choose", "POST", {"id": a})[0] == 403


def test_the_move_waits_for_the_yes_and_shares_only_through_the_one_writer(door):
    old_folder(door.root)
    assert call(door, "/api/people/move", "POST", {"name": "Sam"})[0] == 400
    assert (door.root / "profile.json").exists()
    assert call(door, "/api/people/move", "POST", {"name": "Sam", "confirm": "move"})[0] == 200
    assert "Quillby" not in "".join(p.read_text(encoding="utf-8") for p in (door.root / people.SHARED).rglob("*.json"))
    assert shared.load(door.root / people.SHARED) == shared.empty()  # nothing learned yet


def test_the_screen_says_what_keeping_apart_does_not_do():
    screen = (server.STATIC / "app.js").read_text(encoding="utf-8")
    assert "does not protect them from each other" in screen and "I will move your data" in screen


def test_a_fresh_folder_keeps_no_mark_a_one_person_version_would_accept(root):
    home.resolve(str(root))
    people.add(root, "Sam")
    with pytest.raises(SystemExit):
        home.resolve(str(root))


def test_a_move_goes_on_when_sharing_fails(root):
    old_folder(root)

    def fail(target):
        raise ValueError

    assert people.load(root) == [] and people.move(root, "Sam", fail) == people.load(root)[0]["id"]


def test_a_second_start_during_the_move_is_refused(root):
    old_folder(root)
    lock = people.take(root)

    def while_moving(target):
        with pytest.raises(people.PeopleError):
            people.take(root)

    people.move(root, "Sam", while_moving)
    people.release(lock)


def test_after_a_delete_that_failed_nothing_more_is_answered_for_that_person(door, monkeypatch):
    (a, folder, _), _ = two(door.root)
    door.choose(a)

    def busy(*args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(people.shutil, "rmtree", busy)
    assert call(door, "/api/everything", "DELETE", {"confirm": "delete", "id": a, "name": "Sam"}, person=a)[0] == 500
    assert door.app is None and door.gone
    monkeypatch.undo()
    people.finish_delete(door.root)
    assert not folder.exists()


def test_a_run_known_from_somebody_else_is_never_the_first_or_a_saving():
    rows = [{"portal_id": 1, "portal": "P", "link": str(n), "company": "c", "state": "ready", "tokens": 10,
             "known_on_pc": n == 0} for n in range(2)]
    assert server._pairs(rows) == []


@pytest.mark.parametrize("moves", range(6))
def test_a_one_person_version_never_takes_a_half_moved_folder_for_a_new_one(root, monkeypatch, moves):
    old_folder(root)
    real, done = people.os.replace, []

    def stopping(source, target):
        if people.Path(source).parent == root and people.Path(target).parent.name.startswith("p-"):
            if len(done) == moves:
                raise KeyboardInterrupt
            done.append(source)
        real(source, target)

    monkeypatch.setattr(people.os, "replace", stopping)
    try:
        people.move(root, "Sam", lambda target: None)
    except KeyboardInterrupt:
        pass
    if not (root / "profile.json").exists():  # with its profile still there, nothing has left it yet
        with pytest.raises(SystemExit):
            home.resolve(str(root))


def test_a_file_in_two_places_names_both_and_says_nothing_is_lost(root):
    old_folder(root)

    def stop(target):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        people.move(root, "Sam", stop)
    (root / "cv.pdf").write_bytes(b"%PDF")
    with pytest.raises(people.PeopleError, match="Nothing is lost") as raised:
        people.move(root, "Sam", lambda target: None)
    assert str(root / people.PEOPLE) in str(raised.value)


def test_a_profile_saved_by_an_older_window_after_the_move_is_said(door):
    old_folder(door.root)
    people.move(door.root, "Sam", lambda target: None)
    assert door.people()["left_behind"] is False
    home.save_profile(door.root, profile("me", "Late"))
    assert door.people()["left_behind"] is True


def test_a_delete_refused_at_once_is_said_and_the_app_goes_on(door):
    (a, folder, _), _ = two(door.root)
    door.choose(a)
    people.shutil.rmtree(folder)
    assert call(door, "/api/everything", "DELETE", {"confirm": "delete", "id": a, "name": "Sam"}, person=a)[0] == 409
    assert door.app is not None and not door.gone


def test_a_run_of_the_app_has_nobody_at_the_terminal(root, monkeypatch):
    """qa2: the id stood where the person at the terminal stands, so the first question would have crashed."""
    (_, (b, _, _)) = two(root)
    seen = {}
    monkeypatch.setattr("hireloop.agent.command", lambda args: seen.update(vars(args)) or 0)
    assert cli.main(["run", "https://x.test/j", "--home", str(root), "--person", b, "--lent"]) == 0
    assert seen.get("person") is None and seen["person_id"] == b


def test_a_person_without_a_folder_is_refused_not_passed_over(monkeypatch):
    monkeypatch.setattr("hireloop.agent.command", lambda args: pytest.fail("a run started"))
    assert cli.main(["run", "https://x.test/j", "--person", "p-000000000000"]) == 3


def test_on_the_screen_a_person_is_added_and_two_of_one_name_can_be_told_apart(door):
    with open_page() as page:
        page.goto(f"{door.url}/#{door.token}")
        page.get_by_placeholder("Name").fill("Sam")
        page.get_by_role("button", name="Add a person").click()
        page.get_by_text("Upload your CV").wait_for()
    assert door.app is not None
    people.add(door.root, "Sam")
    door.app = None  # as after closing and starting again
    with open_page() as page:
        page.goto(f"{door.url}/#{door.token}")
        page.get_by_role("button", name="number 2").wait_for()
        page.get_by_role("button", name="number 1").click()
        page.get_by_text("Upload your CV").wait_for()


def test_a_folder_that_is_not_on_the_list_is_nobodys(root):
    two(root)
    stray = "p-ffffffffffff"
    (root / people.PEOPLE / stray).mkdir()
    with pytest.raises(people.PeopleError):
        people.folder(root, stray)


@pytest.mark.parametrize("state", ["waiting", "working", "needs_you"])
def test_a_person_is_not_deleted_while_a_run_of_theirs_is_not_over(door, state):
    (a, folder, _), _ = two(door.root)
    door.choose(a)
    door.app.jobs.wake.clear()
    door.app.jobs.items.append({"id": "j9", "state": state})
    with pytest.raises(server.Problem):
        door.delete()
    assert folder.exists() and not door.gone
