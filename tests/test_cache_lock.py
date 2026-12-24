"""A run killed while saving leaves its lock: the next one takes it over, and unsaved learning is said."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from hireloop import cache, summary

ROOT = Path(__file__).resolve().parents[1]
KILLED = """
import sys, time
from hireloop import cache
class Log:
    def write(self, *a, **k): pass
def stuck(self, *a):
    print("saving", flush=True)
    time.sleep(60)
cache.Snapshot._write = stuck
snap = cache.load(sys.argv[1], Log(), "v")
snap._learned.append(("jobs", "x", {}))
snap.save("killed", Log())
"""


class Log:
    def __init__(self):
        self.lines = []

    def write(self, event, **fields):
        self.lines.append({"event": event, **fields})


def save(folder):
    log = Log()
    snap = cache.load(folder, log, "v")
    snap.learn_site("practice", {"submit": [{"by": "css", "value": "button"}]})
    return snap.save("next", log), log.lines


def test_the_lock_of_a_killed_save_is_taken_over_at_once(tmp_path):
    child = subprocess.Popen([sys.executable, "-c", KILLED, str(tmp_path)], stdout=subprocess.PIPE, text=True, cwd=ROOT)
    assert child.stdout.readline().strip() == "saving"
    child.kill()
    child.wait()
    assert (tmp_path / ".lock").exists()
    started = time.monotonic()
    version, lines = save(tmp_path)
    assert version == 1 and time.monotonic() - started < 3, lines
    assert not (tmp_path / ".lock").exists()


def test_a_living_owners_lock_is_kept_and_the_person_is_told(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "LOCK_WAIT_S", 0.3)
    mine = json.dumps({"pid": os.getpid(), "started": cache.process_started(os.getpid())})
    (tmp_path / ".lock").write_text(mine, encoding="utf-8")
    version, lines = save(tmp_path)
    assert version is None and (tmp_path / ".lock").read_text(encoding="utf-8") == mine
    said = summary.lines([x for x in lines if x["event"] == "step"])
    assert any("could not save what I learned" in line for line in said)


def test_a_lock_older_than_any_save_is_taken_over(tmp_path):
    (tmp_path / ".lock").write_text("", encoding="utf-8")
    old = time.time() - cache.STALE_S - 5
    os.utime(tmp_path / ".lock", (old, old))
    assert save(tmp_path)[0] == 1
