"""A run the app starts has its standard input open for as long as it lives (ini-51r.44, qa1's FAIL).

On Windows a child that is handed that same pipe while the run is reading it never starts up: every job hung
at "Opening the page". These tests use a real pipe, held open, as app/child.py does.
"""

import ast
import contextlib
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop.app import child, home
from tests.test_app import app  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
FORM = b"""<title>Job at Acme</title><form><label for="first_name">First Name*</label><input id="first_name" required>
<button type="submit">Submit application</button></form>"""


CHECK = b"<title>One moment</title><p>Are you a person?</p>"


@pytest.fixture
def pages():
    """What the server answers, one body after another; the last one stays."""
    bodies = [FORM]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = bodies.pop(0) if len(bodies) > 1 else bodies[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/j", bodies
    server.shutdown()
    server.server_close()


@contextlib.contextmanager
def started(url, folder, *flags, facts=None):
    """A run as the app starts it: app/child.py, the pipe held open. Ended by us if it does not end."""
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | ({"first_name": "Robin"} if facts is None else facts)
    home.save_profile(folder, person)
    with (folder / "out.txt").open("wb") as out:
        run = child.start([sys.executable, "-m", "hireloop", "run", url, "--home", str(folder), "--no-ai", *flags], out)
    try:
        yield run
    finally:
        if run.poll() is None:
            subprocess.run(["taskkill", "/PID", str(run.pid), "/T", "/F"] if sys.platform == "win32"
                           else ["kill", str(run.pid)], stdin=subprocess.DEVNULL, capture_output=True)
            run.wait(30)
        with contextlib.suppress(OSError):
            run.stdin.close()


def send(run, message):
    run.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
    run.stdin.flush()


def said(folder):
    return (folder / "out.txt").read_text(encoding="utf-8", errors="replace")[-900:]


def log_of(folder):
    return "".join(p.read_text(encoding="utf-8") for p in (folder / "runs").glob("*.jsonl"))


def until_waiting(run, folder):
    end = time.monotonic() + 90
    while '"waiting": true' not in log_of(folder):
        assert run.poll() is None and time.monotonic() < end, said(folder)
        time.sleep(0.3)


def test_done_sent_while_the_run_goes_on_arrives(pages, tmp_path):
    url, bodies = pages
    bodies[:] = [CHECK, FORM]
    with started(url, tmp_path, "--ask") as run:
        until_waiting(run, tmp_path)
        send(run, {"do": "go_on"})  # "show" would open a window: the window has its own tests
        run.wait(timeout=90)
    assert run.returncode == 0 and '"outcome": "ready"' in log_of(tmp_path), said(tmp_path)


def test_a_lent_answer_arrives_and_is_used(pages, tmp_path):
    """The person has no first name on file: only what came down the pipe can fill the box."""
    with started(pages[0], tmp_path, "--ask", "--lent", facts={}) as run:
        send(run, {"do": "lent", "answer_book": {"first name|*run": "Overpipe"}, "agreed": {}})
        run.wait(timeout=90)
    assert "Overpipe" in log_of(tmp_path) and '"outcome": "ready"' in log_of(tmp_path), said(tmp_path)


def test_a_run_whose_app_is_gone_while_it_waits_ends(pages, tmp_path):
    url, bodies = pages
    bodies[:] = [CHECK]
    with started(url, tmp_path, "--ask") as run:
        until_waiting(run, tmp_path)
        run.stdin.close()
        run.wait(timeout=60)
    assert '"outcome": "needs_person"' in log_of(tmp_path)


def test_a_child_inside_a_run_reads_nothing_of_the_apps_pipe():
    code = ("import subprocess, sys\n"
            "from hireloop.channel import Channel, own_input\n"
            "channel = Channel(own_input())\n"
            "child = subprocess.run([sys.executable, '-c', 'import sys; print(repr(sys.stdin.read()))'],"
            " capture_output=True, text=True, timeout=30)\n"
            "print(child.stdout.strip(), channel.expect('go_on', 20)['do'])\n")
    run = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        run.stdin.write(b'{"do": "go_on"}\n')
        run.stdin.flush()
        assert run.wait(timeout=60) == 0
        assert run.stdout.read().decode().strip() == "'' go_on"
    finally:
        if run.poll() is None:
            run.kill()
        run.stdin.close()


@pytest.fixture
def form(pages):
    return pages[0]


@pytest.mark.parametrize("flags", [["--ask"], ["--ask", "--lent"]], ids=["ask", "lent"])
def test_a_run_with_an_open_pipe_ends(form, tmp_path, flags):
    home.save_profile(tmp_path, home.new_profile(True))
    with (tmp_path / "out.txt").open("wb") as out:
        run = subprocess.Popen([sys.executable, "-m", "hireloop", "run", form, "--home", str(tmp_path), *flags],
                               cwd=ROOT, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
        try:
            if "--lent" in flags:
                run.stdin.write(b'{"do": "lent", "answer_book": {}, "agreed": {}}\n')
                run.stdin.flush()
            run.wait(timeout=90)  # the pipe stays open all the while
        finally:
            if run.poll() is None:
                subprocess.run(["taskkill", "/PID", str(run.pid), "/T", "/F"] if sys.platform == "win32"
                               else ["kill", str(run.pid)], capture_output=True)
                run.wait(30)
            run.stdin.close()
    said = (tmp_path / "out.txt").read_text(encoding="utf-8", errors="replace")
    assert run.returncode in (0, 2), said[-600:]


def test_every_child_of_a_run_is_given_a_standard_input_of_its_own():
    """Not only git: whatever the run starts must never be handed the app's pipe."""
    bare = []
    for path in sorted((ROOT / "hireloop").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and ast.unparse(node.func) in ("subprocess.run", "subprocess.Popen",
                                                                         "subprocess.check_output"):
                if not {keyword.arg for keyword in node.keywords} & {"stdin", "input"}:
                    bare.append(f"{path.name}:{node.lineno}")
    assert not bare


def test_a_job_through_the_app_itself_is_filled(app, pages):
    """qa1's way: the app starts the run with its own queue, pipe and all."""
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(app.folder, person)
    job = app.add_jobs([pages[0]])["jobs"][0]
    until = time.monotonic() + 90
    while app.jobs.get(job["id"])["state"] in ("waiting", "working") and time.monotonic() < until:
        time.sleep(0.5)
    assert app.jobs.get(job["id"])["state"] == "ready", app.show(app.jobs.get(job["id"]))["now"]


def test_the_command_takes_the_pipe_for_itself():
    source = (ROOT / "hireloop" / "agent.py").read_text(encoding="utf-8")
    assert "Channel(own_input())" in source and "Channel(sys.stdin" not in source
