"""The line from the app to a run (ini-51r.44, A10 and A13)."""

import io
import json
import subprocess
import sys

import pytest

from hireloop.app import home
from hireloop.channel import Channel
from tests.test_app import app  # noqa: F401  (fixtures)

GOOD = {"do": "lent", "answer_book": {"q|*run": "Blue"}, "agreed": {"w|*run": "2026-01-05"}}


def channel(*lines):
    return Channel(io.StringIO("".join(line + "\n" for line in lines)))


def test_the_message_waited_for_is_taken_and_no_other():
    c = channel('{"do": "go_on"}', json.dumps(GOOD))
    assert c.expect("lent", 2) == GOOD and c.ignored == ["unasked"]


@pytest.mark.parametrize("line, why", [
    ("not json", "broken"), ("[1]", "broken"), ('{"do": "open", "value": "x"}', "unknown"),
    ('{"do": "lent"}', "unknown"), ('{"do": "lent", "answer_book": {"q|acme.test|acme": "x"}, "agreed": {}}', "unknown"),
    ('{"do": "code", "value": ""}', "unknown"), ('{"do": "code", "value": 5}', "unknown"),
    ('{"do": "go_on", "x": "' + "a" * 1_100_000 + '"}', "too long"),
])
def test_a_broken_unknown_or_oversized_line_is_ignored_by_kind_only(line, why):
    c = channel(line)
    assert c.expect("lent", 1) is None and c.ignored == [why]


def test_nothing_sent_and_a_closed_pipe_give_nothing():
    assert channel().expect("lent", 1) is None


def test_what_came_before_it_was_asked_for_does_not_answer():
    c = channel('{"do": "code", "value": "111111"}')
    import time

    time.sleep(0.3)
    c.drop_waiting()
    assert c.expect("code", 0.3) is None and c.ignored == ["unasked"]


def test_lent_answers_go_over_the_runs_input_and_never_into_the_profile(app):
    home.save_profile(app.folder, home.new_profile(True))
    before = (app.folder / "profile.json").read_bytes()
    child = subprocess.Popen([sys.executable, "-c", "import sys; print(sys.stdin.readline(), end='')"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    app.jobs._send(child, {"do": "lent", "answer_book": {"q|*run": "Zélie"}, "agreed": {}})
    line = child.communicate(timeout=20)[0].decode("utf-8")
    assert json.loads(line)["answer_book"] == {"q|*run": "Zélie"}
    assert (app.folder / "profile.json").read_bytes() == before


def test_long_answers_in_any_script_arrive(app):
    """arch C1: three answers of 5,000 Urdu letters, and fourteen long English ones, all on one line."""
    urdu = {f"q{n}|*run": "ک" * 5000 for n in range(3)}
    english = {f"e{n}|*run": "a" * 5000 for n in range(14)}
    child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.readline())"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    app.jobs._send(child, {"do": "lent", "answer_book": urdu | english, "agreed": {}})
    line = child.communicate(timeout=30)[0]
    message = Channel(io.BytesIO(line)).expect("lent", 5)
    assert message["answer_book"] == urdu | english


def test_answers_that_were_announced_and_did_not_arrive_stop_the_run(tmp_path):
    from hireloop import agent
    from hireloop.browser import open_page

    with open_page() as page:
        page.route("**/*", lambda r: r.abort())
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "runs",
                        profile_path="profiles/test.json", lent=agent.MISSING)
    assert end["outcome"] == "needs_person" and "did not arrive" in end["reason"]


def test_old_lent_entries_go_and_a_company_called_run_stays(tmp_path):
    book = {"q|run": "old lent", "w|*run": "lent", "q|acme.test|run": "for the company Run", "q|acme.test|acme": "x"}
    home.save_profile(tmp_path, home.new_profile(True) | {"answer_book": book, "once": ["q|run"]})
    home.forget_lent(tmp_path)
    saved = home.load_profile(tmp_path)
    assert sorted(saved["answer_book"]) == ["q|acme.test|acme", "q|acme.test|run"] and "once" not in saved


def test_the_app_removes_old_lent_entries_when_it_starts(tmp_path):
    from hireloop.app import server

    home.save_profile(tmp_path, home.new_profile(True) | {"answer_book": {"q|run": "old lent"}})
    server.App(tmp_path, True)
    assert home.load_profile(tmp_path)["answer_book"] == {}
