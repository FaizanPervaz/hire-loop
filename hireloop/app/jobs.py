"""The queue: one run at a time, each a process of its own, followed through its raw log."""

import ipaddress
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from hireloop import store
from hireloop.app import child, home, view
from hireloop.runlog import read_run

MAX_WAITING = 3  # runs waiting for the person while another one works


def link_problem(link: str, test_person: bool) -> str | None:
    """Why this link is not opened, else None. Only https, and nothing on this PC or a private network."""
    parts = urlsplit(link)
    local = parts.hostname in ("127.0.0.1", "localhost")
    if test_person and local and parts.scheme in ("http", "https"):  # practice pages on this PC
        return None
    if parts.scheme != "https" or not parts.hostname:
        return "Only https links can be opened."
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parts.hostname, 443)}
    except OSError:
        return "This address could not be found."
    if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        return "This address points to this PC or a private network."
    return None


STOPPED_EARLY = "This run stopped before it finished. Nothing was submitted. Start it again."


class Jobs:
    def __init__(self, folder: Path, start=None):
        self.folder, self.items = folder, []
        self.start = start or self._process
        self.processes: dict = {}  # job id -> its run, working or waiting for the person
        self._local = threading.local()  # the job a thread is starting
        self.lock = threading.RLock()  # also held by whoever writes the profile
        self.wake = threading.Event()
        threading.Thread(target=self._work, daemon=True).start()

    def add(self, link: str, problem: str | None = None) -> dict:
        with self.lock:
            job = {"id": f"j{len(self.items) + 1}", "link": link, "host": urlsplit(link).hostname,
                   "problem": problem, "state": "could_not" if problem else "waiting", "run_id": None,
                   "stop": False, "earlier": [], "once": {"answer_book": {}, "agreed": {}}}
            self.items.append(job)
        self.wake.set()
        return job

    def carry_on(self, job: dict, once: dict, send: bool = False) -> None:
        """Run the same application again with what was just answered; its numbers add up."""
        with self.lock:
            job["earlier"].append(view.summary(self.lines(job)) | {"run_id": job["run_id"]})
            for part, lent in once.items():
                job["once"][part] |= lent
            job |= {"state": "waiting", "run_id": None, "stop": False, "problem": None, "send": send}
        self.wake.set()

    def _forget_stale(self, job: dict) -> None:
        """A lent value belongs to the profile value it came from: changed since, it is forgotten."""
        profile = home.load_profile(self.folder)
        for key, (path, was) in list(job.get("belongs", {}).items()):
            if profile is None or home.basis(profile, path) != was:
                job["once"]["answer_book"].pop(key, None)
                del job["belongs"][key]

    def _send(self, process, message: dict) -> None:
        """One line on the run's standard input. A run that is gone simply does not get it."""
        try:
            process.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
            process.stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass

    def get(self, ident: str) -> dict | None:
        return next((j for j in self.items if j["id"] == ident), None)

    def _process(self, link: str, hosts: tuple = (), lent: dict | None = None,
                 send: bool = False) -> subprocess.Popen:
        command = [sys.executable, "-m", "hireloop", "run", link, "--home", str(self.folder)]
        # A window of the person's own asks nothing: no help window, no sign-in (ini-51r.42).
        command.append("--send" if send else "--ask")
        if lent:  # without it the agent ignores every lent answer
            command.append("--lent")
        if send:  # a window of the person's own; it closes with the app like every run
            command.append("--send")
        for host in hosts:  # other sites the person said yes to
            command += ["--allow-host", host]
        with self._output(getattr(self._local, "job", "run")).open("wb") as out:  # its first line is the run id
            process = child.start(command, out)
        if lent:
            self._send(process, {"do": "lent"} | lent)
        return process

    def _output(self, ident: str) -> Path:
        folder = self.folder / "out"
        folder.mkdir(exist_ok=True)
        return folder / f"{ident}.txt"

    def _run_id(self, job: dict, before: set) -> str | None:
        """The id the run prints first. Guessed from the new logs only while no other run could have made one."""
        output = self._output(job["id"])
        first = output.read_text(encoding="utf-8", errors="replace").split("\n") if output.exists() else [""]
        ident = first[0].strip()
        if len(first) > 1 and (self.folder / "runs" / f"{ident}.jsonl").exists():
            return ident
        if len(self.processes) > 1:
            return None
        new = set((self.folder / "runs").glob("*.jsonl")) - before
        return min(new).stem if new else None

    def close(self) -> None:
        """The app is ending: every run ends with it, working or waiting."""
        for process in list(self.processes.values()):
            if process.poll() is None:
                self._end(process)

    def tell(self, job: dict, message: dict) -> bool:
        """A line to a run that waits for the person; False when it does not wait."""
        process = self.processes.get(job["id"])
        if job["state"] != "needs_you" or process is None:
            return False
        self._send(process, message)
        return True

    def stop(self, job: dict) -> None:
        with self.lock:
            job["stop"] = True
            if job["state"] == "waiting":  # it is never started
                job["state"] = "stopped"
        self.wake.set()

    def _end(self, process) -> None:
        """Ask the run to end; after 5 seconds end it and the browser it started, by its own process id."""
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
            process.wait(5)
            return
        except (AttributeError, OSError, ValueError, subprocess.TimeoutExpired):
            pass
        if os.name == "nt" and getattr(process, "pid", None):
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
        elif getattr(process, "pid", None):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.terminate()

    def _next(self) -> dict | None:
        """One run works; up to MAX_WAITING more wait for the person; never two on one site at once.

        A run that goes on after the person has helped works beside the next one: two at once then.
        A site is the host of the link and, once a run has reached it, the host of the form. The form
        host of a company page not opened before is not known until it is.
        """
        states = [j["state"] for j in self.items]
        if "working" in states or states.count("needs_you") >= MAX_WAITING:
            return None
        forms = {j["host"]: j["form_host"] for j in self.items if j.get("form_host")}  # link host -> form host
        busy = {host for j in self.items if j["state"] == "needs_you" for host in (j["host"], j.get("form_host"))}
        return next((j for j in self.items if j["state"] == "waiting"
                     and j["host"] not in busy and forms.get(j["host"], j["host"]) not in busy), None)

    def _work(self) -> None:
        while True:
            with self.lock:
                job = self._next()
                if job:
                    job["state"], job["started"] = "working", time.monotonic()
                    threading.Thread(target=self._guarded, args=(job,), daemon=True).start()
                    continue
            self.wake.wait(0.5)
            self.wake.clear()

    def _guarded(self, job: dict) -> None:
        try:
            self._run(job)
        except Exception as failure:  # one job never ends the queue
            job["state"], job["problem"] = "could_not", f"It could not be started ({type(failure).__name__})."
        finally:
            self.processes.pop(job["id"], None)
            self.wake.set()

    def _run(self, job: dict) -> None:
        runs = self.folder / "runs"
        runs.mkdir(exist_ok=True)
        before = set(runs.glob("*.jsonl"))
        self._output(job["id"]).unlink(missing_ok=True)
        hosts = job.get("hosts") or ()
        with self.lock:
            home.use_cv(self.folder)
        self._forget_stale(job)
        # What this run's picks are picked for is what the profile says now, not when the person answers.
        profile = home.load_profile(self.folder)
        job["picked_for"] = home.basis(profile, home.PICK) if profile else None
        once = job.get("once") or {}
        lent = {"lent": once} if any(once.values()) else {}
        if job.get("send"):
            lent["send"] = True
        self._local.job = job["id"]
        process = self.start(job["link"], *([hosts] if hosts else []), **lent)
        self.processes[job["id"]] = process
        while process.poll() is None:
            job["run_id"] = job["run_id"] or self._run_id(job, before)
            if job["stop"]:
                self._end(process)
                break
            lines = self.lines(job)
            job["form_host"] = next((x.get("form_host") for x in lines if x.get("event") == "run_start"), None) \
                or job.get("form_host")
            state = "needs_you" if view.waits(lines) else "working"
            if state != job["state"]:
                job["state"] = state
                self.wake.set()
            time.sleep(0.5)
        job["run_id"] = job["run_id"] or self._run_id(job, before)
        if job["run_id"]:  # recorded before the job reads as ended
            store.record(self.folder / "hireloop.db", runs / f"{job['run_id']}.jsonl")
        if job["stop"]:
            job["state"] = "stopped"
        elif job["run_id"] is None:
            job["state"], job["problem"] = "could_not", "The run ended before it wrote anything."
        else:
            summary = view.summary(self.lines(job))
            job["state"] = summary["state"] if summary["state"] != "working" else "could_not"
            if summary["state"] == "working":  # no end line: it was killed or closed under way
                job["problem"] = STOPPED_EARLY

    def lines(self, job: dict) -> list[dict]:
        path = self.folder / "runs" / f"{job['run_id']}.jsonl"
        return read_run(path)[0] if job["run_id"] and path.exists() else []

    def sending(self, job: dict) -> str | None:
        """The last thing the window of this run said: a state, or None when no window was opened."""
        path = self.folder / "runs" / str(job["run_id"]) / "sending.jsonl"
        if not job["run_id"] or not path.exists():
            return None
        said = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.endswith("}")]
        return said[-1]["state"] if said else None

    def show(self, job: dict, after: int = -1) -> dict:
        summary = view.summary(self.lines(job))
        summary["events"] = [e for e in summary["events"] if e["n"] > after]
        state = job["state"]
        if state == "waiting":
            summary["now"] = "Waiting for the job before it"
        if state == "working" and not summary["events"] and after < 0:
            summary["now"] = "Opening the page"
        if job["problem"]:
            summary["now"] = job["problem"]
        if state == "stopped":
            summary["now"] = "Stopped"
        if summary["seconds"] is None:
            summary["seconds"] = round(time.monotonic() - job["started"]) if state in ("working", "needs_you") else 0
        for earlier in job.get("earlier", []):  # one application, however many runs it took
            for name in ("tokens", "ai_calls", "seconds"):
                summary[name] += earlier[name] or 0
            summary["cost_usd"] = None if None in (summary["cost_usd"], earlier["cost_usd"]) \
                else summary["cost_usd"] + earlier["cost_usd"]
            summary["tokens_known"] = summary["tokens_known"] and earlier["tokens_known"]
            summary["company"] = summary["company"] or earlier["company"]
            if earlier.get("contact") == "sent" or summary["contact"] == "none":
                summary["contact"] = earlier.get("contact", summary["contact"])
        # One application: the label of its start, except "first time", which a later run of it may no longer say.
        if job.get("earlier") and (summary["site"] in (None, "first") or job["earlier"][0]["site"] not in (None, "first")):
            summary["site"] = job["earlier"][0]["site"] or summary["site"]
        return summary | {k: job[k] for k in ("id", "link", "host", "state", "problem", "run_id")} \
            | {"rounds": len(job.get("earlier", [])) + 1}

    def picture(self, job: dict) -> Path | None:
        if not job["run_id"]:
            return None
        folder = self.folder / "runs" / job["run_id"]
        found = [p for p in (folder / "final.png", folder / "live.png") if p.exists()]
        return found[0] if found else None


def page_pictures(folder: Path, run_id: str, lines: list[dict]) -> list[Path | None]:
    """One entry per page of the run, in order: its picture, or None when there is none."""
    left = sum(1 for x in lines if x.get("event") == "step" and x.get("kind") == "next_page" and x.get("ok"))
    runs = folder / "runs" / run_id
    wanted = [runs / f"page-{n}.png" for n in range(1, left + 1)] + [runs / "final.png"]
    return [path if path.exists() else None for path in wanted]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
