"""The gate without visits to portals: two jobs per local copy, one cache per copy.

Rule for every box: it holds the right value, or nothing. Some boxes must hold the right value.
The AI is a script, so this says nothing about how well the real model reads a question.
"""

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from hireloop import agent, ai
from hireloop.browser import open_page
from tests.local_gate_pages import PAY, PAY_ELSEWHERE, PORTALS

ROOT = Path(__file__).parent.parent
READ = (("legally authorized", "work_authorized"), ("legally eligible", "work_authorized"), ("sponsorship", "needs_sponsorship"),
        ("days in the office", "willing_onsite"), ("compensation", "salary_expectation"), ("salary", "salary_expectation"),
        ("how did you hear", "how_heard"), ("state or", "state"), ("pronouns", "pronouns"), ("previously been employed", "prior_employment"),
        ("gender", "gender"), ("address", "address"), ("preferred name", "preferred_name"), ("twitter", "other_links"))

# control id -> (the right value, must it be filled). A radio group: its name -> the right option.
WANT = {
    "lever": {"name": ("Jordan Sample", True), "email": ("jordan.sample@example.com", True), "location": ("San Francisco, CA, USA", True),
              "legal": ("Yes", True), "office": ("No", False), "pay": (PAY, True), "cv": ("resume.pdf", True), "company": ("Example Analytics Ltd", False)},
    "workable": {"first": ("Jordan", True), "last": ("Sample", True), "dial": ("United States +1", True), "cv": ("resume.pdf", True),
                 "address": ("100 Example Street, San Francisco, California 94105, United States", False), "pay": (PAY, True), "athens": ("", False), "privacy": (True, False)},
    "ashby": {"name": ("Jordan Sample", True), "cv": ("resume.pdf", True), "autofill": ("", False), "europe": ("No", False), "owned": ("", False),
              "pay": ("", False), "uk": ("Visa Required", False)},
    "greenhouse": {"first": ("Jordan", True), "preferred": ("Jordan", True), "cv": ("resume.pdf", True), "state": ("California", True),
                   "twitter": ("", False), "pronouns": ("They/them", True), "employed": ("I have not previously been employed at Affirm", True),
                   "sponsor": ("No", True), "why": ("", False)},
    "teamtailor": {"first": ("Jordan", True), "cv": ("resume.pdf", True), "hear": ("Social Media (LinkedIn, Facebook etc)", True),
                   "gender": ("Prefer not to say", True), "address": ("100 Example Street, San Francisco CA 94105, United States", True)},
}

# The same form with no job place: the app does not choose; a text box says both amounts, each with what it is for.
WANT["lever_no_place"] = WANT["lever"] | {"pay": (f"{PAY} for a job in United States; {PAY_ELSEWHERE} for a job in another country", True)}

HELD = """([ids]) => Object.fromEntries(ids.map(id => {
  const radios = document.querySelectorAll(`input[type=radio][name="${id}"]`);
  if (radios.length) return [id, ([...radios].find(r => r.checked) || {}).value || ""];
  const e = document.getElementById(id);
  if (!e) return [id, null];
  if (e.tagName === "BUTTON") return [id, /select an option/i.test(e.textContent) ? "" : e.textContent];
  if (e.type === "file") return [id, e.files.length ? e.files[0].name : ""];
  if (e.type === "checkbox") return [id, e.dataset.answer !== undefined ? e.dataset.answer : (e.checked || "")];
  if (e.tagName === "SELECT") return [id, e.value === "" ? "" : e.options[e.selectedIndex].text];
  return [id, e.value];
}))"""


def person(tmp_path, without=()):
    """The invented applicant with every detail, as the app saves one; only the CV path is ours."""
    source = ROOT / "tests" / "data" / "profiles" / "full.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    folder = tmp_path / "profiles"
    folder.mkdir()
    shutil.copy(ROOT / "profiles" / "resume.pdf", folder / "resume.pdf")
    for fact in without:
        data["facts"].pop(fact, None)
    data["facts"]["resume"] = str(folder / "resume.pdf")
    (folder / "person.json").write_text(json.dumps(data), encoding="utf-8")
    return folder / "person.json"


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def ask(**kwargs):
        seen.append(kwargs.get("purpose"))
        answers = []
        asked = json.loads(kwargs["prompt"])
        meant = lambda label: next((m for words, m in READ if words in label.lower()), "unknown")
        if isinstance(asked, list):  # the short form, on a site already known: the number of the choice
            return {"a": [next((n for n, c in enumerate(choices, 1) if c == meant(label).replace("_", " ")), 0) for label, choices in asked]}
        for q in asked.get("questions", []):
            meaning = meant(q["label"])
            answers.append({"n": q["n"], "meaning": {"meaning": meaning, "polarity": "positive", "country": "US" if meaning in ("work_authorized", "needs_sponsorship") else None,
                                                     "when": "past" if meaning == "prior_employment" else "now" if meaning in ("work_authorized", "needs_sponsorship") else None,
                                                     "employer": "this" if meaning == "prior_employment" else None},
                            "options": {o: o.lower() for o in q.get("options", [])}})
        return {"answers": answers}

    monkeypatch.setattr(ai, "ask", ask)
    return seen


class Portal(BaseHTTPRequestHandler):
    name = ""

    def do_GET(self):
        body = PORTALS[self.name](2 if self.path.endswith("/2") else 1).encode()
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.mark.parametrize("name", list(PORTALS))
def test_two_jobs_on_the_local_copy(name, tmp_path, calls):
    handler = type("P", (Portal,), {"name": name})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    wrong, missing, lines, failed = [], [], [], []
    who = person(tmp_path)
    try:
        with open_page() as page:
            for job in (1, 2):
                before = len(calls)
                end = agent.run(page, f"http://127.0.0.1:{server.server_port}/{name}/jobs/{job}", cache_dir=tmp_path / "cache",
                                profile_path=who, runs_dir=tmp_path / "runs")
                held = page.evaluate(HELD, [list(WANT[name])])
                for ident, (right, must) in WANT[name].items():
                    value = held[ident]
                    if value is None:
                        continue  # not on this job's page
                    if value not in ("", False) and value != right and not (ident == "cv" and str(value).endswith(".pdf")):
                        wrong.append(f"job {job} {ident}={value!r}")
                    if must and value in ("", False):
                        missing.append(f"job {job} {ident}")
                if page.evaluate("() => window.accepted === true"):
                    wrong.append(f"job {job} accepted all cookies")
                if end["outcome"] == "failed":
                    failed.append(f"job {job}: {end['reason']}")
                lines.append(f"job {job}: {end['outcome']}, AI calls {len(calls) - before}, {(end['reason'] or '')[:160]}")
    finally:
        server.shutdown()
        server.server_close()
    print("\n".join([name, *lines, f"WRONG {wrong}", f"NOT FILLED {missing}", f"RUN FAILED {failed}"]))
    assert not wrong, f"wrong values: {wrong}"
    assert not failed, f"the run says it failed: {failed}"
    assert not missing, f"left empty although the profile holds it: {missing}"


def test_a_person_without_an_address_does_not_send_the_guessed_one(tmp_path, calls):
    """The box the site pre-filled ends empty, or the run does not call the form ready and names the address."""
    handler = type("P", (Portal,), {"name": "workable"})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    who = person(tmp_path, without=("street", "postal_code", "address", "city", "state", "current_location"))
    try:
        with open_page() as page:
            end = agent.run(page, f"http://127.0.0.1:{server.server_port}/workable/jobs/1", cache_dir=tmp_path / "cache",
                            profile_path=who, runs_dir=tmp_path / "runs")
            held = page.evaluate("() => document.getElementById('address').value")
    finally:
        server.shutdown()
        server.server_close()
    print(f"no address: box={held!r} outcome={end['outcome']} reason={(end['reason'] or '')[:200]}")
    assert held == "" or (end["outcome"] != "ready" and "address" in (end["reason"] or "").lower()), \
        f"the guessed address stays and the run says {end['outcome']}: {held!r}"
