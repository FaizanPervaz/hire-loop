"""A folder LEARNED BY AN OLDER VERSION, then three visits with this one: 0 AI calls from the second on (ini-51r.46).

The released F and G, taken from this repository's own history into a temporary folder, each run one job on the
gate's Greenhouse copy (several questions are read as unknown there). This checkout then runs three more jobs of
the same company on the SAME folder. The other gate files cannot see this: their folders are made by this version.
"""
import json
import os
import re
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from tests import app_gate

NEW = Path(__file__).resolve().parent.parent
RESULTS = []


def check(name, good, seen=""):
    RESULTS.append((bool(good), name if good else f"{name} | {str(seen)[:300]}"))


def facts(checkout: Path) -> dict:
    """The person as that version knows one: its own full.json, so that it refuses no field."""
    found = json.loads((checkout / "tests/data/profiles/full.json").read_text(encoding="utf-8"))["facts"]
    found.update(city="Karachi", state="Sindh", country_of_residence="PK", phone_country="PK",
                 phone="+92 300 0000000", postal_code="74000", current_location="Karachi, Sindh, Pakistan")
    del found["resume"]
    return {f"facts.{k}": v for k, v in found.items()}


def with_app(checkout: Path, home: Path, log: Path, work):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(NEW / "tests/app_gate_hook"), str(checkout)]),
               HIRELOOP_NO_OUTSIDE="1", APP_GATE_COUNTRY="phone_country", PYTHONIOENCODING="utf-8")
    with open(log, "w", encoding="utf-8") as out:
        app = subprocess.Popen([sys.executable, "-m", "hireloop", "app", "--test-person", "--home", str(home),
                                "--no-browser"], env=env, cwd=checkout, stdout=out, stderr=subprocess.STDOUT)
    try:
        address = None
        for _ in range(300):
            found = re.search(r"http://127\.0\.0\.1:\d+/#\S+", log.read_text(encoding="utf-8"))
            if found or app.poll() is not None:
                address = found and found[0]
                break
            time.sleep(0.1)
        if not address:
            raise RuntimeError("the app did not start: " + log.read_text(encoding="utf-8")[-300:])
        base, token = address.split("/#")
        chosen = [""]  # several people: every request names the chosen one
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def api(method, path, body=None, raw=None):
            data = raw if raw is not None else None if body is None else json.dumps(body).encode()
            request = urllib.request.Request(f"{base}/api/{path}", data=data, method=method,
                                             headers={"X-Token": token, "X-Person": chosen[0],
                                                      "Content-Type": "application/json"})
            with opener.open(request, timeout=30) as reply:
                return json.load(reply)

        folder = [home]  # several people: the person's own folder, once there is one

        def run(link):
            before = set((folder[0] / "runs").glob("*.jsonl"))
            job = api("POST", "jobs", {"links": [link]})["jobs"][0]["id"]
            for _ in range(150):
                seen = api("GET", f"jobs/{job}")
                if seen["state"] not in ("waiting", "working", "needs_you"):
                    break
                time.sleep(2)
            time.sleep(1)
            written = set((folder[0] / "runs").glob("*.jsonl")) - before
            check("a run log was written where the calls are counted", written, str(folder[0]))  # else 0 says nothing
            return seen, app_gate.ai_calls(written)

        def whoever():
            """With several people the old folder is moved first, as its owner would; else nothing to do."""
            try:
                found = api("GET", "people")
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    return  # one person only: no such door
                raise
            check("the old folder asks to be moved", found["move_needed"], found)
            chosen[0] = api("POST", "people/move", {"name": "Robin", "confirm": "move"})["person"]
            folder[0] = home / "people" / chosen[0]

        work(api, run, folder, whoever)
    finally:
        if app.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(app.pid)], capture_output=True)
            app.wait(30)


def released(sha: str, into: Path) -> Path:
    """The product as that release had it. A clone without its history fails here: never a skip."""
    packed = into.with_suffix(".tar")
    subprocess.run(["git", "archive", "--format=tar", "-o", str(packed), sha], cwd=NEW, check=True)
    with tarfile.open(packed) as tar:
        tar.extractall(into, filter="data")
    return into


@pytest.mark.parametrize("sha", ["d04ad2b", "bf6d41c"], ids=["F", "G"])
def test_a_folder_learned_by_an_older_version_costs_nothing_from_the_second_visit(sha, tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "RESULTS", [])
    OLD, OUT = released(sha, tmp_path / "old"), tmp_path
    home = OUT / "home"
    home.mkdir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), app_gate.TwoCompanies)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link = lambda n: f"http://127.0.0.1:{server.server_address[1]}/acme/jobs/{n}"
    app_gate.make_cv(OUT / "cv.pdf")

    def old(api, run, folder, whoever):
        api("POST", "cv", raw=(OUT / "cv.pdf").read_bytes())
        while api("GET", "cv")["state"] == "reading":
            time.sleep(0.5)
        saved = api("PUT", "profile", {"changes": facts(OLD)})
        check("old version: the person is saved", not saved["refused"], saved["refused"])
        seen, (calls, tokens, purposes) = run(link(1))
        check("old version: its run asked the AI (control)", calls > 0, (calls, seen["state"]))

    def new(api, run, folder, whoever):
        whoever()
        for visit in (1, 2, 3):
            seen, (calls, tokens, purposes) = run(link(visit + 1))
            check(f"new visit {visit}: the run ended", seen["state"] in ("ready", "open", "needs_person"),
                  (seen["state"], seen["now"]))
            if visit > 1:
                check(f"new visit {visit}: 0 AI calls, 0 tokens", calls == 0 and tokens == 0, f"{calls} {purposes}")
            print("VISIT", visit, calls, tokens, purposes, seen["state"])

    try:
        with_app(OLD, home, OUT / "old.txt", old)
        check("the old version left learned files", any((home / "cache").rglob("*.json")))
        learned = {p.relative_to(home / "cache").as_posix(): p.read_bytes() for p in (home / "cache").rglob("*.json")}
        with_app(NEW, home, OUT / "new.txt", new)
        moved = next((home / "people").iterdir()) if (home / "people").is_dir() else home
        kept = [n for n, held in learned.items()  # there, and byte for byte what the old version wrote (arch)
                if (moved / "cache" / n).exists() and (moved / "cache" / n).read_bytes() == held]
        check("what was learned moved with the person", kept == list(learned), (len(kept), len(learned)))
        print("CACHE", len(kept), "of", len(learned), "SHARED", sorted(p.relative_to(home / "shared").as_posix()
                                                                      for p in (home / "shared").rglob("*.json")))
        for q in (home / "shared").rglob("*.json"):
            held = json.loads(q.read_text(encoding="utf-8"))
            print("SHARED-HOLDS", q.name, "questions", len(held.get("questions", {})), "systems", sorted(held.get("systems", {})))
    finally:
        server.shutdown()
    red = [line for good, line in RESULTS if not good]
    assert RESULTS and not red, "\n".join(red)
