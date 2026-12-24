"""Routes and safety (systemdesign §14). Standard library only.

Only this PC (127.0.0.1, checked Host), only this window (a token in the address
after #, sent as a header, foreign Origin refused). Errors and the server log
carry no value.
"""

import json
import os
import re
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from hireloop import salary, countries, cvlines, fields, pages, people, shared, store
from hireloop.app import home, jobs, view, valid
from hireloop.profile import LENT
from hireloop.runlog import RunLog, read_run, totals
from hireloop.text import normalise

STATIC = Path(__file__).with_name("static")
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/app.css": ("app.css", "text/css")}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
MAX_CV = 10 * 1024 * 1024
MAX_JSON = 256 * 1024
_EMPLOYER_LISTS = ("prior_employers", "interviewed_companies", "relative_companies")


class Problem(Exception):
    def __init__(self, status: int, message: str, field: str | None = None):
        super().__init__(message)
        self.status, self.field = status, field


class App:
    """What the routes work on."""

    def __init__(self, folder: Path, test_person: bool, start=None, whose: tuple | None = None):
        self.folder, self.test_person = folder, test_person
        self.person = whose[1] if whose else None  # whose folder this is, when there are several people
        self.jobs = jobs.Jobs(folder, start, whose)
        self.token = secrets.token_urlsafe(32)
        self.cv = {"state": "none", "message": "", "found": [], "dropped": 0, "tokens": 0, "cost_usd": 0}
        self.lock = self.jobs.lock
        home.forget_lent(folder)  # an older version lent through the profile and could leave entries behind

    def profile(self) -> dict:
        return home.load_profile(self.folder) or home.new_profile(self.test_person, self.person or "me")

    # CV

    def upload(self, data: bytes) -> None:
        if not data.startswith(b"%PDF"):
            raise Problem(400, "That file is not a PDF.")
        if self.cv["state"] == "reading":
            raise Problem(409, "Your CV is still being read.")
        before = (self.folder / "cv.pdf").read_bytes() if (self.folder / "cv.pdf").exists() else None
        (self.folder / "cv.pdf").write_bytes(data)
        with self.lock:
            if data != before:
                home.cv_changed(self.folder)
            home.use_cv(self.folder)  # in use at once, also when the details were saved before it
        self.cv = self.cv | {"state": "reading", "message": "Reading your CV", "found": [], "dropped": 0}
        threading.Thread(target=self._read_cv, daemon=True).start()

    def _read_cv(self) -> None:
        log = None
        try:
            from hireloop import cv

            log = RunLog(self.folder / "cv-runs", site="cv", company="cv")
            found = cv.read(self.folder / "cv.pdf", log)
            state, message = "done", "Read. Check what was found."
        except Exception as failure:
            found = {"found": [], "dropped": 0}
            known = type(failure).__name__ == "CvError"
            state = "failed"
            message = str(failure) if known else f"The CV could not be read ({type(failure).__name__})."
        used = totals(log.lines) if log else {}
        self.cv = {"state": state, "message": message, "found": found["found"], "dropped": found["dropped"],
                   "tokens": used.get("total_tokens", 0), "cost_usd": used.get("list_cost_usd") or 0}

    # profile

    def state(self) -> dict:
        saved = home.load_profile(self.folder)
        has_cv = (self.folder / "cv.pdf").exists()
        step = "apply" if saved else "profile" if has_cv else "cv"
        return {"has_cv": has_cv, "has_profile": bool(saved), "missing": home.missing(self.profile()), "next": step,
                "test_person": self.test_person}

    def put_profile(self, changes: dict) -> dict:
        if not isinstance(changes, dict) or len(changes) > 500:
            raise Problem(400, "Nothing to save.")
        with self.lock:
            read = {item["path"]: item for item in self.cv["found"]}
            profile = self.profile()
            try:
                updated, wrong = home.apply_valid(profile, changes)  # one bad field loses nothing else
            except home.Refused as refused:
                raise Problem(400, str(refused), refused.path) from None
            before = home.values(profile)
            for path, value in changes.items():
                if path not in wrong and path in read and read[path]["value"] == value:
                    updated["origin"][path] = {"from": "cv", "quote": read[path]["quote"]}
                    if before.get(path) != value:  # taken from the CV; what they type keeps their yes
                        about = home._ABOUT_THE_CV.get(path, ())  # one stated in this very save was said seeing it
                        home.take_back(updated, [name for name in about if f"facts.{name}" not in changes])
            if (self.folder / "cv.pdf").exists():
                updated["facts"]["resume"] = str(self.folder / "cv.pdf")
            home.save_profile(self.folder, updated)
        return {"missing": home.missing(updated), "refused": wrong}

    # jobs

    def add_jobs(self, links) -> dict:
        if not isinstance(links, list) or not 0 < len(links) <= 20 \
                or not all(isinstance(x, str) and len(x) < 2000 for x in links):
            raise Problem(400, "Give between 1 and 20 links.")
        if not home.load_profile(self.folder):
            raise Problem(400, "Save your details first.")
        added = []
        for link in dict.fromkeys(x.strip() for x in links if x.strip()):
            if any(j["link"] == link and not j["problem"] for j in self.jobs.items):
                added.append({"id": None, "link": link, "problem": "This link is already in your list below."})
                continue
            job = self.jobs.add(link, jobs.link_problem(link, self.test_person))
            added.append({"id": job["id"], "link": link, "problem": job["problem"]})
        return {"jobs": added}

    def tell(self, ident: str, message: dict) -> dict:
        """Pass what the person did on the card to the run that waits for it."""
        if not self.jobs.tell(self.job(ident), message):
            raise Problem(409, "Nothing is waiting for this.")
        return {}

    def again(self, ident: str) -> dict:
        """The same application once more, on the same card."""
        job = self.job(ident)
        if job["state"] in ("waiting", "working", "needs_you") or (job["problem"] and not job["run_id"]):
            raise Problem(409, "This one cannot be run again now.")
        self.jobs.carry_on(job, {})
        return {}

    def show(self, job: dict, after: int = -1) -> dict:
        """One application as its card tells it: its saving against the first application on that site."""
        shown = self.jobs.show(job, after)
        texts = {line["n"]: line["text"] for line in cvlines.stored(self.folder)} if shown.get("filled") else {}
        for filled in shown.get("filled", []):  # the log holds line numbers; the words stay in the person's folder
            if quoted := [texts[n] for n in filled.pop("cv_lines", []) if n in texts]:
                filled["source"] = "Your CV: " + " / ".join(f"“{text}”" for text in quoted)
        if shown["state"] in ("waiting", "working", "needs_you") or not shown["run_id"]:
            return shown
        near = self.folder / "runs" / shown["run_id"] / "near.json"
        if near.exists():  # the line of the CV that held a "No" back, named where the box is
            close = json.loads(near.read_text(encoding="utf-8"))
            for entry in shown["open"]:
                if line := close.get(entry["at"]):
                    entry["why"] = f"Your CV comes near this, but does not say it: “{line}”. For you to answer."
        path = self.folder / "runs" / shown["run_id"] / "drafts.json"
        if path.exists():  # the texts written for the person, with the lines of the CV they rest on
            written = json.loads(path.read_text(encoding="utf-8"))
            for entry in shown["written"]:
                draft = written.get(entry["at"], {})
                entry["text"], entry["lines"] = draft.get("text", ""), draft.get("lines", [])
                entry["options"] = draft.get("options", [])
        if job.get("compared", (None,))[0] != shown["run_id"]:
            row = next((r for r in self._applications() if r["run_id"] == shown["run_id"]), None)
            job["compared"] = (shown["run_id"], row)
        row = job["compared"][1]
        if row and row["saving"] is not None:
            shown["saving"] = {"first_tokens": row["first_tokens"], "percent": row["saving"]}
        shown["first_unfinished"] = bool(row and row["first_state"] not in (None, "ready"))
        return shown

    def job(self, ident: str) -> dict:
        job = self.jobs.get(ident)
        if job is None:
            raise Problem(404, "There is no such job.")
        return job

    def allow(self, ident: str) -> dict:
        """The person says yes to the form being on the other site named; the same application goes on."""
        job = self.job(ident)
        host = view.summary(self.jobs.lines(job))["other_site"]
        if not host or job["state"] in ("waiting", "working", "needs_you"):
            raise Problem(409, "There is nothing to allow.")
        job["hosts"] = (*job.get("hosts", ()), host)
        self.jobs.carry_on(job, {})
        return {}

    def answers(self, ident: str, given) -> dict:
        job = self.job(ident)
        lines = self.jobs.lines(job)
        shown_now = view.summary(lines)
        # Empty boxes, written texts, and filled ones the person wants otherwise: all are answers of theirs.
        open_questions = {q["question"]: q for q in [*shown_now["open"], *shown_now["written"], *shown_now["filled"]]
                          if q.get("question")}
        start = next((x for x in lines if x.get("event") == "run_start"), None)
        if not isinstance(given, list) or not start:
            raise Problem(400, "Nothing to save.")
        # The key of a company is the run's own, never a piece of the address; None means not sure.
        company, saved, once = start.get("answer_key"), [], {"answer_book": {}, "agreed": {}}
        picks = {f"{key}|{LENT}": value for key, value in view.picked(lines).items()}
        once["answer_book"] |= picks  # what is typed below wins over a pick
        kept_from: dict = {}  # lent key -> the profile field the answer was also saved to
        shown = start["job"].get("company_name") or ""
        for item in given:
            question = open_questions.get(item.get("question") if isinstance(item, dict) else None)
            value = str(item.get("value", "")).strip()[:5000] if question else ""
            if not value:
                continue
            where, lent = question["keeps"], f"{question['key']}|{LENT}"
            if where == "agreement":
                if value.lower() != "yes":
                    continue  # no is no: the box stays unticked
                wording = normalise(question["label"], shown)
                if company:
                    with self.lock:
                        profile = self.profile()
                        profile.setdefault("agreed", {})[f"{wording}|{company}"] = jobs.now()[:10]
                        home.save_profile(self.folder, profile)
                once["agreed"][f"{wording}|{LENT}"] = jobs.now()[:10]
            else:
                if where == "profile" and not self._keep_in_profile(question, value, start):
                    where = "nothing"
                elif where == "company" and company:
                    with self.lock:
                        profile = self.profile()
                        profile["answer_book"][f"{question['key']}|{company}"] = value
                        home.save_profile(self.folder, profile)
                    store.save_answer(self.folder / "hireloop.db", company, question["key"],
                                      json.dumps(question["options"]), value, jobs.now())
                once["answer_book"][lent] = value  # this application uses it, kept or not
                picks.pop(lent, None)
                if where == "profile":
                    kept_from[lent] = question["path"]
            saved.append({"question": question["question"], "saved": where if company or where != "agreement"
                          else "nothing"})
        if saved and job["state"] not in ("waiting", "working", "needs_you"):
            profile = self.profile()
            belongs = job.setdefault("belongs", {})
            for key in [k for k, (path, _) in belongs.items() if path == home.PICK]:  # the latest picks only
                del belongs[key]
                job["once"]["answer_book"].pop(key, None)
            picked_for = job.get("picked_for", home.basis(profile, home.PICK))
            belongs.update({key: (home.PICK, picked_for) for key in picks})
            belongs.update({key: (path, home.basis(profile, path)) for key, path in kept_from.items()})
            self.jobs.carry_on(job, once)
        return {"saved": saved}

    def _keep_in_profile(self, question: dict, value: str, start: dict) -> bool:
        """Put a typed answer into its field only when that cannot state something the person did not say."""
        path, polarity = question["path"], question.get("polarity")
        entry = home.entry_for(path)
        said = {"yes": True, "no": False}.get(value.strip().lower())
        if polarity == "negative" and said is not None:
            said = not said  # "Are you free of any agreement?" asks the opposite
        current = home.values(self.profile()).get(path)
        if path.startswith("facts.") and path[6:] in _EMPLOYER_LISTS:
            # Only a company the page names for sure; a piece of the address is never an employer.
            company = start["job"].get("company_name") if start.get("answer_key") else None
            if not company or said is not True or polarity not in ("positive", "negative"):
                return False
            typed = [*(current or []), company] if company not in (current or []) else current
        elif entry.control == "yes_no":
            if said is None or polarity not in ("positive", "negative"):
                return False
            typed = said
        elif polarity is not None:
            return False  # a yes or no says nothing about a text field
        elif entry.control in ("list", "many_of", "countries"):
            if current:
                return False  # a list is never replaced from here
            typed = [v.strip() for v in value.split(",") if v.strip()]
        else:
            typed = value
        try:
            if self.put_profile({path: typed})["refused"]:
                return False
        except Problem:
            return False
        return True

    def _applications(self) -> list[dict]:
        """The runs, with the rounds of one application as one line; tokens and time added up."""
        found: list[dict] = []
        for row in store.applications(self.folder / "hireloop.db"):
            path = self.folder / "runs" / f"{row['run_id']}.jsonl"
            shown = view.summary(read_run(path)[0]) if path.exists() else {"state": "could_not", "open": []}
            row |= {"state": shown["state"], "waiting_for": len(shown["open"]),
                    "known_on_pc": shown.get("site") == "known_here",
                    "asked": {question["label"] for question in shown["open"]}}
            last = next((r for r in reversed(found) if r["link"] == row["link"]), None)
            if last and last["state"] != "ready":
                found.remove(last)
                asked = row["asked"]
                row["asked"] = asked | last["asked"]
                row["answered"] = (last["asked"] | last.get("answered", set())) - asked
                for name in ("tokens", "cost_usd", "ai_calls", "seconds"):
                    row[name] = None if None in (row[name], last[name]) else row[name] + last[name]
                row |= {"visit": last["visit"], "rounds": last["rounds"] + 1, "known_on_pc": last["known_on_pc"]}
            else:
                row["rounds"] = 1
            found.append(row)
        first: dict = {}
        for row in found:
            base = first.setdefault(row["portal_id"], row)
            # A system first seen through somebody else's learning has no first run of this person's to save against.
            alone = base is row or base["known_on_pc"]
            both = not alone and base["state"] == row["state"] == "ready" and base["tokens"]
            row["saving"] = round(100 * (1 - row["tokens"] / base["tokens"]), 1) if both else None
            row["first_tokens"], row["first_state"] = base["tokens"], None if alone else base["state"]
            row["compared_with"] = None if alone else base["run_id"]
            if row["known_on_pc"]:
                row["visit"] = "known on this PC"
        return found

    def run_lines(self, run_id: str) -> list[dict]:
        """The log of a run of this folder; anything but a known run id is not found."""
        path = self.folder / "runs" / f"{run_id}.jsonl"
        if not re.fullmatch(r"[A-Za-z0-9-]{1,200}", run_id) or not path.is_file():
            raise Problem(404, "There is no such run.")
        return read_run(path)[0]

    def pages(self, run_id: str) -> dict:
        """What "Look at the filled form" shows: which pages have a picture, and every value filled."""
        lines = self.run_lines(run_id)
        shown = view.summary(lines)
        start = next((x for x in lines if x.get("event") == "run_start"), {})
        return {"pages": [p is not None for p in jobs.page_pictures(self.folder, run_id, lines)],
                "filled": shown["filled"], "link": start.get("url", ""), "contact": shown["contact"]}

    def page_picture(self, run_id: str, number: str) -> Path:
        pictures = jobs.page_pictures(self.folder, run_id, self.run_lines(run_id))
        if not (number.isascii() and number.isdecimal() and 1 <= int(number) <= len(pictures)) \
                or pictures[int(number) - 1] is None:
            raise Problem(404, "There is no such picture.")
        return pictures[int(number) - 1]

    def results(self) -> dict:
        rows = self._applications()
        baseline = []
        for path in sorted((self.folder / "runs").glob("*.jsonl")):
            lines = read_run(path)[0]
            if any(x.get("agent") == "baseline" for x in lines):
                end = next((x for x in lines if x.get("event") == "run_end"), {})
                baseline.append({"result": end.get("outcome"), "seconds": (end.get("duration_ms") or 0) / 1000}
                                | totals(lines))
        pairs = _pairs(rows)
        for row in rows:  # question labels are for counting here, not for the screen
            row.pop("asked", None)
            row.pop("answered", None)
        return {"runs": rows, "pairs": pairs, "agent": _averages(rows, "tokens", "cost_usd"),
                "baseline": _averages(baseline, "total_tokens", "list_cost_usd")}


def _pairs(rows: list[dict]) -> list[dict]:
    """Per portal the first application and the second, and how much less AI the second one needed."""
    by_portal: dict = {}
    for row in rows:
        by_portal.setdefault(row["portal_id"], []).append(row)
    found = []
    for applications in by_portal.values():
        if applications[0].get("known_on_pc"):
            continue
        first = applications[0]
        later = [row for row in applications[1:] if row["link"] != first["link"]] or applications[1:]
        sides = [None if row is None else
                 {name: row.get(name) for name in ("company", "state", "tokens", "cost_usd", "seconds")}
                 | {"answers": len(row.get("answered", ()))} for row in (first, later[0] if later else None)]
        one, two = sides
        both = two and one["state"] == two["state"] == "ready" and one["tokens"]
        found.append({"portal": first["portal"], "first": one, "second": two,
                      "less_ai": round(100 * (1 - two["tokens"] / one["tokens"]), 1) if both else None})
    return found


def _averages(rows: list[dict], tokens: str, cost: str) -> dict | None:
    if not rows:
        return None
    return {"runs": len(rows), "success_rate": round(100 * sum(r.get("state", r.get("result")) == "ready" for r in rows) / len(rows)),
            "tokens": round(sum(r[tokens] or 0 for r in rows) / len(rows)),
            "cost_usd": sum(r[cost] or 0 for r in rows) / len(rows),
            "seconds": round(sum(r["seconds"] or 0 for r in rows) / len(rows))}


RESTART = 75  # the exit code that asks the start file to start the app again


class Door:
    """Several people, one of them per process, chosen at the start (systemdesign §14).

    Nothing but the list, adding, moving and choosing is answered before somebody is chosen, and after
    that every request names the same person. To change the person the app is closed and started again.
    """

    def __init__(self, root: Path, test_person: bool, start=None):
        self.root, self.test_person, self.start = root, test_person, start
        self.token = secrets.token_urlsafe(32)
        self.app: App | None = None
        self.gone = False  # the chosen person was deleted or left: this process has nothing left to do
        self.again = False  # left for another person: the app is to be started anew
        self.lock = threading.Lock()

    def people(self) -> dict:
        return {"people": people.load(self.root), "chosen": self.app.person if self.app else None,
                "move_needed": people.needs_move(self.root), "left_behind": people.left_behind(self.root)}

    def add(self, name) -> dict:
        with self.lock:
            self._not_chosen_yet()
            return self._choose(people.add(self.root, name)["id"])

    def choose(self, ident) -> dict:
        with self.lock:
            if self.app and ident == self.app.person:
                return {"person": ident}
            self._not_chosen_yet()
            return self._choose(ident)

    def move(self, name, confirm) -> dict:
        """The one person's data becomes the first person's, after the yes."""
        with self.lock:
            self._not_chosen_yet()
            if confirm != "move" or not people.needs_move(self.root):
                raise Problem(400, "Nothing was moved.")
            common = self.root / people.SHARED

            def share(target: Path) -> None:
                if (target / "profile.json").exists():
                    shared.from_cache(common, target / "profile.json", target / "runs", target / "cache")

            return self._choose(people.move(self.root, name, share))

    def who(self) -> dict | None:
        """Whom this process works for, read from the list and the folder each time it is asked."""
        app = self.app
        if app is None:
            return None
        listed = people.load(self.root)
        mine = next((p for p in listed if p["id"] == app.person), None)
        if mine is None:
            return None  # not on the list: nobody is named
        name = mine["name"].strip()
        same = [p for p in listed if p["name"].strip() == name]
        day = [p for p in same if p["added"] == mine["added"]]
        # The mark the start screen uses for two of one name.
        mark = "" if len(same) < 2 else \
            f"added {mine['added']}" + (f", number {day.index(mine) + 1}" if len(day) > 1 else "")
        return {"name": name or "New person", "named": bool(name), "mark": mark,
                "others": [p["name"].strip() or "New person" for p in listed if p["id"] != app.person],
                "has_cv": (app.folder / "cv.pdf").exists(), "has_details": (app.folder / "profile.json").exists(),
                "applications": len(list((app.folder / "runs").glob("*.jsonl")))}

    def meant(self, ident, typed) -> bool:
        """Whether a deletion names the chosen person: their id, and their name as typed (or "delete" with none)."""
        if self.app is None or ident != self.app.person or not isinstance(typed, str):
            return False
        name = next((p["name"] for p in people.load(self.root) if p["id"] == ident), None)
        if name is None:
            return False
        name = name.strip()
        return typed.strip().casefold() == (name or "delete").casefold()

    def _busy(self) -> None:
        app = self.app
        if app.cv["state"] == "reading" or any(j["state"] in ("waiting", "working", "needs_you") for j in app.jobs.items):
            raise Problem(409, "Stop the running jobs and let your CV be read first.")

    def switch(self) -> None:
        """Leave this person for good: one person per process, so another is chosen in a new start."""
        with self.lock:
            self._busy()
            self.app.jobs.close()
            self.app, self.gone, self.again = None, True, True

    def delete(self) -> None:
        with self.lock:
            app = self.app
            self._busy()
            people.folder(self.root, app.person)  # a refusal is said, and the app goes on
            self.app, self.gone = None, True  # first: no screen may hold a file open while it goes
            people.delete(self.root, app.person)

    def _not_chosen_yet(self) -> None:
        if self.app or self.gone:
            raise Problem(409, "To change the person, close hireloop and start it again.")

    def _choose(self, ident) -> dict:
        folder = people.folder(self.root, ident)
        saved = home.load_profile(folder)
        if saved and saved.get("id") != ident:
            raise Problem(409, "The details in this folder belong to somebody else. Nothing was opened.")
        test_person = bool(saved["fictional"]) if saved else self.test_person
        if not test_person and os.environ.get("CLAUDECODE"):
            raise Problem(403, "A real person's details are not used inside an AI coding session.")
        self.app = App(folder, test_person, self.start, (self.root, ident))
        self.app.token = self.token
        return {"person": ident}


class Handler(BaseHTTPRequestHandler):
    app: App | None
    door: Door | None = None
    timeout = 30

    def log_message(self, *args) -> None:  # route and status only, never a body
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                            ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self, limit: int) -> bytes:
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > limit:
            raise Problem(413, "That is too large.")
        return self.rfile.read(int(length))

    def _data(self) -> dict:
        try:
            data = json.loads(self._body(MAX_JSON))
        except ValueError:
            raise Problem(400, "That could not be read.") from None
        if not isinstance(data, dict):
            raise Problem(400, "That could not be read.")
        return data

    def _allowed(self) -> str:
        """The path, after the checks every request passes."""
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        if self.headers.get("Host") not in hosts:
            raise Problem(403, "Not allowed.")
        origin = self.headers.get("Origin")
        if origin is not None and origin not in [f"http://{h}" for h in hosts]:
            raise Problem(403, "Not allowed.")
        path = urlsplit(self.path).path
        token = self.headers.get("X-Token", "").encode("utf-8", "replace")
        if path.startswith("/api/") and not secrets.compare_digest(token, (self.door or self.app).token.encode()):
            raise Problem(403, "Open the app from the address it printed.")
        return path

    def _handle(self, method: str) -> None:
        try:
            self._route(method, self._allowed())
        except Problem as problem:
            self._json({"error": str(problem), "field": problem.field}, problem.status)
        except people.PeopleError as error:
            self._json({"error": str(error), "field": None}, 409)
        except Exception as failure:
            print(f"app: {method} {urlsplit(self.path).path}: {type(failure).__name__}", file=sys.stderr)
            self._json({"error": "Something went wrong in the app.", "field": None}, 500)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def _people_route(self, route: tuple) -> bool:
        """The routes that need nobody chosen; every other one must name the chosen person."""
        door = self.door
        match route:
            case ("GET", "people"):
                self._json(door.people())
            case ("POST", "people"):
                self._json(door.add(self._data().get("name")))
            case ("POST", "people", "choose"):
                self._json(door.choose(self._data().get("id")))
            case ("POST", "people", "move"):
                data = self._data()
                self._json(door.move(data.get("name"), data.get("confirm")))
            case _:
                if door.app is None or self.headers.get("X-Person") != door.app.person:
                    raise Problem(403, "Choose who you are first.")
                return False
        return True

    def _route(self, method: str, path: str) -> None:
        app = self.app
        parts = path.strip("/").split("/")
        if method == "GET" and path in FILES:
            name, kind = FILES[path]
            return self._send(200, (STATIC / name).read_bytes(), f"{kind}; charset=utf-8")
        if parts[0] != "api":
            raise Problem(404, "Not found.")
        route = (method, *parts[1:])
        if self.door:
            if self._people_route(route):
                return None
            app = self.door.app
            if route == ("GET", "state"):
                return self._json(app.state() | {"who": self.door.who()})
            if route == ("POST", "people", "switch"):
                self.door.switch()
                self._json({"again": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            if route == ("DELETE", "everything"):
                data = self._data()
                if data.get("confirm") != "delete" or not self.door.meant(data.get("id"), data.get("name")):
                    raise Problem(400, "Nothing was deleted: the name typed is not the name of this person.")
                try:
                    self.door.delete()
                    self._json({"gone": True})
                except OSError:
                    raise Problem(500, "A file is in use. The deletion is finished when hireloop starts again.") from None
                finally:
                    if self.door.gone:
                        threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
        match route:
            case ("GET", "state"):
                return self._json(app.state())
            case ("POST", "cv"):
                app.upload(self._body(MAX_CV))
                return self._json(app.cv, 202)
            case ("GET", "cv"):
                return self._json(app.cv)
            case ("GET", "country"):  # one list of country names: the one that saving uses
                typed = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
                return self._json({"code": valid.country(typed[:100])})
            case ("GET", "fields"):
                return self._json([vars(entry) for entry in fields.ENTRIES])
            case ("GET", "profile"):
                profile = app.profile()
                proven = {code: countries.country_name(code) for code in home.values(profile).get("facts.citizenship", [])
                          if code not in profile.get("work_status", {})}
                return self._json({"values": home.values(profile), "origin": profile.get("origin", {}),
                                   "proven": proven, "money": {"codes": salary.CODES, "currencyOf": salary.CURRENCY_OF}})
            case ("PUT", "profile"):
                return self._json(app.put_profile(self._data().get("changes")))
            case ("POST", "jobs"):
                return self._json(app.add_jobs(self._data().get("links")))
            case ("GET", "jobs"):
                return self._json([app.show(job) for job in app.jobs.items])
            case ("GET", "jobs", ident):
                after = parse_qs(urlsplit(self.path).query).get("after", ["-1"])[0]
                return self._json(app.show(app.job(ident), int(after) if after.lstrip("-").isdecimal() else -1))
            case ("GET", "jobs", ident, "picture"):
                picture = app.jobs.picture(app.job(ident))
                if not picture:
                    raise Problem(404, "No picture yet.")
                return self._send(200, picture.read_bytes(), "image/png")
            case ("POST", "jobs", ident, "stop"):
                app.jobs.stop(app.job(ident))
                return self._json({})
            case ("POST", "jobs", ident, ("show" | "go_on") as what):
                return self._json(app.tell(ident, {"do": what}))
            case ("POST", "jobs", ident, "code"):
                value = self._data().get("value")
                if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9 -]{1,32}", value.strip()):
                    raise Problem(400, "That does not look like a code.")
                return self._json(app.tell(ident, {"do": "code", "value": value.strip()}))
            case ("POST", "jobs", ident, "answers"):
                return self._json(app.answers(ident, self._data().get("answers")))
            case ("POST", "jobs", ident, "allow"):
                return self._json(app.allow(ident))
            case ("POST", "jobs", ident, "again"):
                return self._json(app.again(ident))
            case ("GET", "runs", run_id, "pages"):
                return self._json(app.pages(run_id))
            case ("GET", "runs", run_id, "pages", number):
                return self._send(200, app.page_picture(run_id, number).read_bytes(), "image/png")
            case ("GET", "results"):
                return self._json(app.results())
            case ("GET", "portals"):
                return self._json(store.portals(app.folder / "hireloop.db"))
            case ("GET", "applications", run_id):
                return self._json(store.steps(app.folder / "hireloop.db", run_id))
            case ("DELETE", "everything"):
                if self._data().get("confirm") != "delete":
                    raise Problem(400, "Nothing was deleted.")
                if any(job["state"] in ("waiting", "working", "needs_you") for job in app.jobs.items):
                    raise Problem(409, "Stop the running jobs first.")
                home.delete_everything(app.folder)
                app.jobs.items.clear()
                return self._json({})
        raise Problem(404, "Not found.")


def serve(app: App | Door, port: int = 0) -> ThreadingHTTPServer:
    """A server bound to this PC only; the caller runs ``serve_forever``."""
    bound = {"app": None, "door": app} if isinstance(app, Door) else {"app": app}
    handler = type("Bound", (Handler,), bound)
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def _saved_profiles(root: Path) -> list[dict | None]:
    folders = [root, *(root / people.PEOPLE).glob("p-*")]
    return [found for found in map(home.load_profile, folders) if found]


def command(args) -> int:
    """`hireloop app`: serve until Ctrl+C."""
    root = people.resolve_root(args.home)
    saved = _saved_profiles(root)
    real = any(not profile.get("fictional") for profile in saved) or not (saved or args.test_person)
    if real and os.environ.get("CLAUDECODE"):
        print("hireloop app: a real person's details are not used inside an AI coding session. "
              "Start it in your own terminal, or add --test-person.", file=sys.stderr)
        return 1
    door = None
    try:
        lock = people.take(root)
    except people.PeopleError as error:
        print(f"hireloop app: {error}", file=sys.stderr)
        return 1
    try:
        people.finish_delete(root)
        for person in people.load(root):  # left by a run that the app did not see end
            home.forget_lent(root / people.PEOPLE / person["id"])
        door = Door(root, args.test_person)
        if people.left_behind(root):
            print(f"hireloop app: a profile.json in {root} was saved by an older window after the data was moved. "
                  "It is not used and nothing was deleted.", file=sys.stderr)
        if getattr(args, "person_id", None):
            door.choose(args.person_id)
        server = serve(door, args.port)
        address = f"http://127.0.0.1:{server.server_address[1]}/#{door.token}"
        print(f"Open this address (it works only on this PC): {address}", flush=True)
        if not args.no_browser:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if door.app:
                door.app.jobs.close()
            server.server_close()
        if door.again:
            print("Starting again for another person. If nothing opens, start hireloop again.", flush=True)
            return RESTART
    except (people.PeopleError, Problem) as error:
        print(f"hireloop app: {error}", file=sys.stderr)
        return 1
    finally:
        people.release(lock)
    return 0
