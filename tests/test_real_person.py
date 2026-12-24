"""The paths only a real person takes (ini-51r.43). The person here is invented; every host is made up or this PC."""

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

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
START = "https://jobs.acme.test/1"
FORM = ('<form><label for="full_name">Full name*</label><input id="full_name" name="full_name" required>'
        '<label for="email">Email*</label><input id="email" name="email" type="email" required>{more}'
        "<button>Hand in</button></form>")
NAME = "Zelphira"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)  # the person is invented
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data |= {"fictional": False, "test_data": True}
    data["facts"] |= {"first_name": NAME, "last_name": "Quorvane", "full_name": f"{NAME} Quorvane",
                      "preferred_name": NAME, "email": "zelphira.quorvane@example.com"}
    (tmp_path / "profile.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


def run(folder, serve):
    with open_page() as page:
        page.context.route("**/*", serve)
        end = agent.run(page, START, cache_dir=folder / "cache", profile_path=folder / "profile.json",
                        runs_dir=folder / "runs", private=True, no_ai=True)
    log = next((folder / "runs").glob("*.jsonl")).read_text(encoding="utf-8")
    return end, [line for line in map(json.loads, log.splitlines()) if line.get("kind") == "fill"]


def going_to(target):
    def serve(route):
        moved = route.request.url == START and target != START
        route.fulfill(content_type="text/html",
                      body=f'<script>location.replace("{target}")</script>' if moved else FORM.format(more=""))
    return serve


def test_a_form_on_the_host_that_was_shown_is_filled(folder):
    end, fills = run(folder, going_to(START))
    assert end["outcome"] == "ready" and fills


@pytest.mark.parametrize("target", ["http://192.168.1.1/f", "http://127.0.0.1:9/f", "http://collect.other.test/f"])
def test_nothing_is_filled_on_a_private_address_or_without_https(folder, target):
    end, fills = run(folder, going_to(target))
    assert fills == [] and end["outcome"] != "ready"


def test_nothing_is_filled_on_another_host_than_the_one_shown_and_the_reason_names_it(folder):
    end, fills = run(folder, going_to("https://collect.other.test/f"))
    assert fills == [] and end["outcome"] == "needs_person" and "collect.other.test" in end["reason"]


def test_a_question_that_names_the_person_leaves_nothing_of_them_in_what_is_learned(folder):
    more = f'<label for="z">{NAME}, what is your favourite colour?*</label><input id="z" required>'
    run(folder, lambda route: route.fulfill(body=FORM.format(more=more), content_type="text/html"))
    kept = [f for name in ("cache", "structures") for f in (folder / name).rglob("*") if f.is_file()]
    assert kept, "nothing was learned, so this proves nothing"
    assert [f.name for f in kept if NAME.lower() in f.read_text(encoding="utf-8").lower()] == []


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


def test_a_host_the_person_allowed_is_filled(folder):
    with open_page() as page:
        page.context.route("**/*", going_to("https://collect.other.test/f"))
        end = agent.run(page, START, cache_dir=folder / "cache", profile_path=folder / "profile.json",
                        runs_dir=folder / "runs", private=True, no_ai=True, allow_hosts=["collect.other.test"])
    assert end["outcome"] == "ready"


def test_the_command_line_hands_the_allowed_hosts_over(monkeypatch):
    seen = {}
    monkeypatch.setattr(agent, "command", lambda args: seen.update(vars(args)) or 0)
    from hireloop import cli

    cli.main(["run", "https://x.test/j", "--allow-host", "a.test", "--allow-host", "b.test"])
    assert seen["allow_host"] == ["a.test", "b.test"]
