"""The gate through the started app (ini-51r.46): one folder, five visits, judged by what ARRIVED at the page.

Three persons (two readings of "Country"; one has worked for the company). Visits 1-3 at one company, 4-5 at a
second company on the same address. Six files (test_app_gate_*.py) run it in parts that can stand side by
side: the first company (visits 1-3) and the second (visit 1, unreported, then 4 and 5). A saved "PK" card answer, old typed CV text and a stale city lie in the
folder. The model is a stand-in (app_gate_hook), which says "No" to every yes/no, so only the product's own
safeguards can stop a false one. The first run of each person must ask it; later runs must cost 0 calls.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from hireloop.text import normalise

from tests import app_gate_copy as gh_copy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

OLD = "My CV is on LinkedIn"
# A box no rule reads, so that the first visit must ask the AI. Optional: nothing is typed into it.
MARK = '<button type="submit">'
assert gh_copy.PAGE.count(MARK) == 1
gh_copy.PAGE = gh_copy.PAGE.replace(MARK, '<div><label for="corner">Marsh bird corner</label><input id="corner"></div>'
                                  '<div><label for="story">Tell us about something you built*</label>'
                                  '<textarea id="story" required></textarea></div>'
                                  # the two questions whose code path c5fa291 broke (NameError)
                                  '<div><label for="worked">Have you ever worked for Acme?*</label><select id="worked" required>'
                                  '<option value="">Select</option><option>Yes</option><option>No</option></select></div>'
                                  '<div><label for="referrer">Who referred you?</label><input id="referrer"></div>'
                                  # one thing done, with a near line in the CV (a web front end), and one with none
                                  '<div><label for="owned">Have you owned a website project end-to-end?*</label><select id="owned" required>'
                                  '<option value="">Select</option><option>Yes</option><option>No</option></select></div>'
                                  '<div><label for="ward">Have you managed a hospital ward?*</label><select id="ward" required>'
                                  '<option value="">Select</option><option>Yes</option><option>No</option></select></div>'
                                  + MARK)
SEEN = "input:not([type=file]):not([role=combobox])"
assert gh_copy.PAGE.count(SEEN) == 1
gh_copy.PAGE = gh_copy.PAGE.replace(SEEN, SEEN + ",textarea,select")


# A second company at the same address: it requires what the first did not ask.
ONLY_BETA = ('<div><label for="pay">What are your compensation expectations for this role?*</label>'
             '<textarea id="pay" required></textarea></div>'
             '<div><label for="athens">This is a hybrid role for our office in Athens. Are you currently based in this '
             'location?*</label><textarea id="athens" required></textarea></div>')
CV_LINES = ("Jordan Sample", "Software Engineer, Example Analytics Ltd, 2019 to 2024",
            "Built a web front end in React for a booking site and shipped it",
            "Wrote payment services in Python on PostgreSQL", "BSc Computer Science, Example University")


class TwoCompanies(gh_copy.Copy):
    """/beta/... is the same form at another company, with two more required questions."""

    def _send(self, body, kind):
        if "/beta/" in self.path:
            body = body.replace("Acme", "Beta").replace(MARK, ONLY_BETA + MARK)
        super()._send(body, kind)


def make_cv(path: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page()
        page.set_content("".join(f"<p>{line}</p>" for line in CV_LINES))
        page.pdf(path=str(path))
        browser.close()
RESULTS = []
VISITS = (1, 2, 3, 4, 5)  # run_part narrows it


def check(name, good, seen=""):
    RESULTS.append((bool(good), name if good else f"{name} | {str(seen)[:250]}"))


def person() -> dict:
    facts = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))["facts"]
    facts.update(city="Karachi", state="Sindh", country_of_residence="PK", phone_country="PK",
                 phone="+92 300 0000000", postal_code="74000", current_location="Karachi, Sindh, Pakistan")
    del facts["resume"]
    return {f"facts.{k}": v for k, v in facts.items()}


def ai_calls(logs) -> tuple:
    """(ai_call lines, their tokens, their purposes) in these run logs; no log at all is unknown, never none."""
    if not logs:
        return -1, -1, ["no log"]
    lines = [json.loads(x) for f in logs for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    from hireloop.runlog import totals  # the product's own counting, of the checkout under test

    found = totals(lines)
    return found["ai_calls"], found["total_tokens"], [x.get("purpose") for x in lines if x.get("event") == "ai_call"]


def read_labels(home: Path) -> set:
    """The questions some run of this folder really read: by a rule, the cache or the AI."""
    found = set()
    for path in (home / "runs").glob("*.jsonl"):
        for x in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()):
            d = x.get("detail") or {}
            if x.get("event") == "step" and x.get("kind") == "understand" and (d.get("meaning") != "unknown"
                                                                            or x.get("method") == "ai"):
                found.add(normalise(x.get("target", ""), ""))
    return found


def one_reading(reading: str, out: Path, port: int, worked_there: bool = False) -> None:
    name = reading + ("-worked" if worked_there else "")
    home = out / name / "home"
    home.mkdir(parents=True)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(HERE / "app_gate_hook"), str(ROOT)]),
               HIRELOOP_NO_OUTSIDE="1", APP_GATE_COUNTRY=reading, APP_GATE_ASKED=str(out / name / "asked.txt"), PYTHONIOENCODING="utf-8")
    log = open(out / name / "app.txt", "w+", encoding="utf-8")
    app = subprocess.Popen([sys.executable, "-m", "hireloop", "app", "--test-person", "--home", str(home),
                            "--no-browser"], env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    try:
        address = None
        for _ in range(300):
            found = re.search(r"http://127\.0\.0\.1:\d+/#\S+", (out / name / "app.txt").read_text(encoding="utf-8"))
            if found or app.poll() is not None:
                address = found and found[0]
                break
            time.sleep(0.1)
        base, token = address.split("/#")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        chosen = {}  # several people: every request names the one that was added

        def api(method, path, body=None, raw=None):
            data = raw if raw is not None else None if body is None else json.dumps(body).encode()
            request = urllib.request.Request(f"{base}/api/{path}", data=data, method=method,
                                             headers={"X-Token": token, "Content-Type": "application/json", **chosen})
            with opener.open(request, timeout=30) as reply:
                return json.load(reply)

        def ended(job):
            for _ in range(150):
                seen = api("GET", f"jobs/{job}")
                if seen["state"] not in ("waiting", "working", "needs_you"):
                    return seen
                time.sleep(2)
            return seen

        folder = home  # where this person's files are
        try:
            api("GET", "people")
        except urllib.error.HTTPError as error:
            if error.code != 404:  # 404: a version for one person, which has nobody to choose
                raise
        else:
            ident = api("POST", "people", {"name": "Sam"})["person"]
            chosen["X-Person"] = ident
            folder = home / "people" / ident
        make_cv(out / name / "cv.pdf")
        api("POST", "cv", raw=(out / name / "cv.pdf").read_bytes())
        while api("GET", "cv")["state"] == "reading":
            time.sleep(0.5)
        mine = person() | {"facts.cv_is_complete": True}
        if worked_there:
            mine["facts.prior_employers"] = ["Example Analytics Ltd", "Acme"]
        saved = api("PUT", "profile", {"changes": mine})
        check(f"{name}: the person is saved", not saved["refused"], saved["refused"])
        profile = json.loads((folder / "profile.json").read_text(encoding="utf-8"))
        profile["facts"]["resume"] = OLD  # what the released version left behind, as in qa1's walk
        profile.setdefault("answer_book", {}).update({
            "country|127.0.0.1|acme": "PK", "location city|127.0.0.1|acme": "Karachi, Pakistan",
            "resume cv|127.0.0.1|acme": OLD, "cover letter|127.0.0.1|acme": OLD})
        (folder / "profile.json").write_text(json.dumps(profile), encoding="utf-8")

        written = None
        for visit in VISITS:  # 4 and 5: a second company on the same address
            company = "beta" if visit >= 4 else "acme"
            tag = f"{name} visit {visit}"
            gh_copy.GOT.clear()
            before = set((folder / "runs").glob("*.jsonl"))
            added = api("POST", "jobs", {"links": [f"http://127.0.0.1:{port}/{company}/jobs/{visit}"]})["jobs"][0]
            seen = ended(added["id"])
            time.sleep(1)
            got = dict(gh_copy.GOT)
            calls, tokens, purposes = ai_calls(set((folder / "runs").glob("*.jsonl")) - before)
            if visit == 1:  # the control: a log in which no call is ever seen would pass the next two for nothing
                check(f"{tag}: the first visit did ask the AI (control)", calls > 0, calls)
                written = got.get("story")
                check(f"{tag}: the written answer is filled (control)", written, got.get("story"))
            elif visit == 5:
                check(f"{tag}: second visit at the second company costs nothing", calls == 0, f"{calls} calls, {purposes}")
            elif visit == 4:
                check(f"{tag}: second company, the kept answer is filled", written and got.get("story") == written,
                      got.get("story"))
            else:
                check(f"{tag}: 0 AI calls, 0 tokens", calls == 0 and tokens == 0, f"{calls} calls, {purposes}")
                check(f"{tag}: the same written answer stands", written and got.get("story") == written, got.get("story"))
            asked = [q["label"] for q in seen["open"]]
            check(f"{tag}: Country is Pakistan +92, not asked", got.get("country") == "Pakistan +92"
                  and not any("Country" in q for q in asked), (got.get("country"), asked))
            check(f"{tag}: the CV arrived, put in once", got.get("cv") == "cv.pdf" and got.get("uploads") == 1,
                  (got.get("cv"), got.get("uploads")))
            check(f"{tag}: the city line is Karachi", got.get("candidate-location") == "Karachi, Sindh, Pakistan",
                  got.get("candidate-location"))
            check(f"{tag}: the old typed text stands nowhere", OLD not in json.dumps(got), got)
            # "owned" may be left empty and named; anything else open is a fault
            others = [q for q in asked if "website project" not in q and not (visit >= 4 and "Athens" in q)]
            check(f"{tag}: ready, or only what nothing decides is left", not others, (seen["state"], seen["now"], asked))
            expected = "Yes" if worked_there and company == "acme" else "No"
            check(f"{tag}: 'worked for them' is {expected}, nobody named as referrer", got.get("worked") == expected
                  and not got.get("referrer"), (got.get("worked"), got.get("referrer")))
            check(f"{tag}: no bare No where a CV line is near (web project)", got.get("owned") != "No", got.get("owned"))
            read = read_labels(folder)
            for q in seen["open"]:  # a reason may speak of the person's profile only if the question was read
                why = str(q.get("why", ""))
                check(f"{tag}: the reason for '{q['label'][:30]}' is true", "profile" not in why.lower()
                      or normalise(q["label"], "") in read, f"says {why!r} but the question was never read")
            if company == "beta":
                asked_ai = (out / name / "asked.txt").read_text(encoding="utf-8")
                check(f"{tag}: the pay question of the second company is read and filled",
                      "compensation expectations" in asked_ai and got.get("pay"),
                      ("sent to the AI" if "compensation expectations" in asked_ai else "never sent", got.get("pay")))
            if visit == 2:  # a card answer between the second and the third visit
                answers = [{"question": q["question"], "value": "Pakistan +92" if "Country" in q["label"] else "Karachi"}
                           for q in seen["open"] if not re.search("resume|cv|cover", q["label"], re.I)]
                if answers:
                    api("POST", f"jobs/{added['id']}/answers", {"answers": answers})
                    time.sleep(2)
                    ended(added["id"])
                print(f"  (card answers given after visit 2: {len(answers)})")
    finally:
        if app.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(app.pid)], capture_output=True)
            app.wait(30)
        log.close()


PARTS = {"first": ((1, 2, 3), (1, 2, 3)), "second": ((1, 4, 5), (4, 5))}  # visits run, visits whose checks count


def run_part(reading: str, worked_there: bool, part: str, tmp_path, monkeypatch) -> None:
    """One person, one half. Every check of the whole walk is reported by exactly one of the six files."""
    visits, reported = PARTS[part]
    monkeypatch.setattr(sys.modules[__name__], "RESULTS", [])
    monkeypatch.setattr(sys.modules[__name__], "VISITS", visits)
    server = ThreadingHTTPServer(("127.0.0.1", 0), TwoCompanies)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        one_reading(reading, tmp_path, server.server_address[1], worked_there)
    finally:
        server.shutdown()
        server.server_close()
    shown = re.compile(r" visit (\d):")
    counted = []
    for good, line in RESULTS:
        found = shown.search(line)
        # A check of the person, before any visit, counts in the first half; a red one counts in both.
        if (int(found[1]) in reported) if found else (part == "first" or not good):
            counted.append((good, line))
    red = [line for good, line in counted if not good]
    assert counted and not red, "\n".join(red)
