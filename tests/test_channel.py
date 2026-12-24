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
    ('{"do": "go_on", "x": "' + "a" * 70000 + '"}', "too long"),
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
    line = child.communicate(timeout=20)[0].decode("ascii")
    assert json.loads(line)["answer_book"] == {"q|*run": "Zélie"}
    assert (app.folder / "profile.json").read_bytes() == before
