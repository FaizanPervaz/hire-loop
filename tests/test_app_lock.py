"""One app per folder of people, whatever the timing: it is part of the wall between them (ini-51r.45)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from hireloop import people

ROOT = Path(__file__).resolve().parents[1]
# A start that says what became of it and, when it got in, stays until it is told to end. "slow" is slow between
# judging a lock dead and taking it, where an app that judges by the lock's content does that.
START = """
import sys, time
from pathlib import Path
from hireloop import people
root, name = Path(sys.argv[1]), sys.argv[2]
judged = getattr(people, "process_started", None)
def slow_judge(pid):
    found = judged(pid)
    if name == "slow" and pid == 999999999:
        print("judged", flush=True)
        time.sleep(2)
    return found
people.process_started = slow_judge
try:
    lock = people.take(root)
except people.PeopleError:
    print("refused", flush=True)
else:
    print("in", flush=True)
    sys.stdin.readline()
"""


def start(root, name):
    return subprocess.Popen([sys.executable, "-c", START, str(root), name], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, cwd=ROOT)


def left_by_a_dead_app(root):
    (root / people.LOCK).write_text(json.dumps({"pid": 999999999, "started": 1}), encoding="utf-8")


def said(child) -> str:
    """Its last word: "in" or "refused"."""
    while (line := child.stdout.readline().strip()) == "judged":
        pass
    return line


def end(*children):
    for child in children:
        child.communicate("\n", timeout=30)


def test_two_starts_over_a_dead_lock_never_both_get_in(tmp_path):
    left_by_a_dead_app(tmp_path)
    slow = start(tmp_path, "slow")
    first = slow.stdout.readline().strip()  # judging, or already in
    other = start(tmp_path, "other")
    try:
        second = said(other)
        assert sorted([said(slow) if first == "judged" else first, second]) == ["in", "refused"]
    finally:
        end(slow, other)


@pytest.mark.parametrize("turn", range(5))
def test_two_starts_at_once_give_one_app(tmp_path, turn):
    left_by_a_dead_app(tmp_path)
    both = [start(tmp_path, "a"), start(tmp_path, "b")]
    try:
        assert sorted(map(said, both)) == ["in", "refused"]
    finally:
        end(*both)


def test_a_start_after_a_kill_gets_in(tmp_path):
    first = start(tmp_path, "a")
    assert said(first) == "in"
    second = start(tmp_path, "b")
    assert said(second) == "refused"
    end(second)
    first.kill()
    first.wait()
    third = start(tmp_path, "c")
    try:
        assert said(third) == "in"
    finally:
        end(third)
