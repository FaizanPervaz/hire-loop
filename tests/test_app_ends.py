"""R1 of the real-person review (ini-51r.43), arch's test as written: the job ends with the app."""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop import people

ROOT = Path(__file__).resolve().parents[1]


def alive(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    found = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return str(pid) in found


@pytest.mark.parametrize("how", ["asked", "killed"])
def test_when_the_app_ends_its_running_job_ends_too(tmp_path, how):
    """The run writes its own process id; the page it opens never finishes loading."""

    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(60)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    home = tmp_path / "home"
    home.mkdir()
    person = people.add(home, "Test")["id"]
    (home / "people" / person / "profile.json").write_text(json.dumps(data | {"id": person}), encoding="utf-8")
    script = tmp_path / "app.py"
    script.write_text(f"""
import argparse, subprocess, threading, time
from hireloop.app import jobs, server
real = subprocess.Popen
def popen(command, *args, **kwargs):
    started = real(command, *args, **kwargs)
    if "run" in command:
        print(started.pid, flush=True)
    return started
jobs.subprocess.Popen = popen
serve = server.serve
def with_job(app, port=0):
    app.app.jobs.add("http://127.0.0.1:{server.server_port}/x")
    return serve(app, port)
server.serve = with_job
server.command(argparse.Namespace(home={str(home)!r}, test_person=True, port=0, no_browser=True, person_id={person!r}))
""", encoding="utf-8")
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
    app = subprocess.Popen([sys.executable, str(script)], cwd=ROOT, stdout=subprocess.PIPE, text=True,
                           env=os.environ | {"PYTHONPATH": str(ROOT)}, **flags)
    child = None
    try:
        for _ in range(10):
            line = app.stdout.readline().strip()
            if line.isdecimal():
                child = int(line)
                break
        assert child and alive(child), "the job did not start"
        time.sleep(3)
        if how == "killed":
            app.kill()
        else:
            import signal
            app.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        deadline = time.monotonic() + 12
        while alive(child) and time.monotonic() < deadline:
            time.sleep(0.5)
        assert not alive(child), "the job, and with it a browser, goes on without the app"
    finally:
        if child and alive(child):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(child), "/T", "/F"], capture_output=True)
            else:
                os.kill(child, 9)
        if app.poll() is None:
            app.kill()
        server.shutdown()
