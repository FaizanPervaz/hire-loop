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

from hireloop import handover, store
from hireloop.app import child, home, view
from hireloop.profile import LENT
from hireloop.runlog import read_run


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
        self.running = None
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

    def _lend(self, once: dict, give: bool) -> None:
        """Answers that may not be kept are in the profile only while their own application runs."""
        with self.lock:
            saved = home.load_profile(self.folder)
            if saved is None:
                return
            # "|*run" marks what was lent: it is taken back after every run, and by the next start.
            for part in ("answer_book", "agreed"):
                kept = {key: value for key, value in saved.get(part, {}).items() if not key.endswith("|" + LENT)}
                if give and once:
                    kept |= once.get(part, {})
                if kept != saved.get(part, {}):
                    saved[part] = kept
                    home.save_profile(self.folder, saved)

    def get(self, ident: str) -> dict | None:
        return next((j for j in self.items if j["id"] == ident), None)

    def _process(self, link: str, hosts: tuple = (), lent: bool = False, send: bool = False) -> subprocess.Popen:
        command = [sys.executable, "-m", "hireloop", "run", link, "--home", str(self.folder)]
        if lent:  # without it the agent ignores every lent answer
            command.append("--lent")
        if send:  # a window of the person's own; it closes with the app like every run
            command.append("--send")
        for host in hosts:  # other sites the person said yes to
            command += ["--allow-host", host]
        with (self.folder / "last-run.txt").open("wb") as out:  # its first line is the run id
            return child.start(command, out)

    def _run_id(self, before: set) -> str | None:
        output = self.folder / "last-run.txt"
        first = output.read_text(encoding="utf-8", errors="replace").split("\n") if output.exists() else [""]
        ident = first[0].strip()
        if len(first) > 1 and (self.folder / "runs" / f"{ident}.jsonl").exists():
            return ident
        new = set((self.folder / "runs").glob("*.jsonl")) - before
        return min(new).stem if new else None

    def close(self) -> None:
        """The app is ending: the running job ends with it."""
        if self.running and self.running.poll() is None:
            self._end(self.running)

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

    def _work(self) -> None:
        while True:
            job = next((j for j in self.items if j["state"] == "waiting"), None)
            if job is None:
                self.wake.wait(1)
                self.wake.clear()
                continue
            try:
                self._run(job)
            except Exception as failure:  # one job never ends the queue
                job["state"], job["problem"] = "could_not", f"It could not be started ({type(failure).__name__})."

    def _run(self, job: dict) -> None:
        runs = self.folder / "runs"
        runs.mkdir(exist_ok=True)
        before = set(runs.glob("*.jsonl"))
        (self.folder / "last-run.txt").unlink(missing_ok=True)
        job["state"], job["started"] = "working", time.monotonic()
        hosts = job.get("hosts") or ()
        with self.lock:
            home.use_cv(self.folder)
        self._forget_stale(job)
        # What this run's picks are picked for is what the profile says now, not when the person answers.
        profile = home.load_profile(self.folder)
        job["picked_for"] = home.basis(profile, home.PICK) if profile else None
        lent = {"lent": True} if any((job.get("once") or {}).values()) else {}
        if job.get("send"):
            lent["send"] = True
        self._lend(job.get("once"), True)
        try:  # what was lent is taken back however the run ends, or fails to start
            process = self.start(job["link"], *([hosts] if hosts else []), **lent)
            self.running = process
            while process.poll() is None:
                job["run_id"] = job["run_id"] or self._run_id(before)
                if job["stop"]:
                    self._end(process)
                    break
                time.sleep(0.5)
        finally:
            self._lend(job.get("once"), False)
        job["run_id"] = job["run_id"] or self._run_id(before)
        if job["run_id"]:  # recorded before the job reads as ended
            store.record(self.folder / "hireloop.db", runs / f"{job['run_id']}.jsonl")
        if job.get("send"):
            state = self.sending(job)
            if state in (handover.SENT, handover.CANNOT_TELL, "handed over", "answered"):  # killed under way too
                state = state if state == handover.SENT else handover.CANNOT_TELL
                store.mark_sent(self.folder / "hireloop.db", handover.job_key(job["link"]), state, "seen")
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
            summary["seconds"] = round(time.monotonic() - job["started"]) if state == "working" else 0
        for earlier in job.get("earlier", []):  # one application, however many runs it took
            for name in ("tokens", "ai_calls", "seconds"):
                summary[name] += earlier[name] or 0
            summary["cost_usd"] = None if None in (summary["cost_usd"], earlier["cost_usd"]) \
                else summary["cost_usd"] + earlier["cost_usd"]
            summary["tokens_known"] = summary["tokens_known"] and earlier["tokens_known"]
            summary["company"] = summary["company"] or earlier["company"]
            if earlier.get("contact") == "sent" or summary["contact"] == "none":
                summary["contact"] = earlier.get("contact", summary["contact"])
        if job.get("earlier"):  # one application: what was true at its start stays true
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
