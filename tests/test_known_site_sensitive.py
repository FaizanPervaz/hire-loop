"""A new sensitive question on a known site is read once and never answered by the AI (ini-51r.46, arch).

It used to stay out of every call. Since a required question nobody read was reported as "not in your profile",
it is read, in the same full reading a first visit gets. What must still hold is stronger than before: read,
never answered, never in the work-out call, the box from the person's own list or empty and named, on every visit.
"""

import json

import pytest

from hireloop import agent
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.text import LEGAL_OR_PERSONAL

# Each question with a word of it that the CV line and the skills list hold, so that a "skill" would be proven.
QUESTIONS = {"Do you hold a blorp security clearance?": "clearance", "Blorp ethnicity": "ethnicity",
             "I agree to the blorp terms": "terms", "Are you a blorp government official?": "government",
             "Have you been convicted of a blorp felony?": "felony",
             "Which blorp group describes you?": "clearance"}  # only its choices say what is asked
BY_CHOICES = "Which blorp group describes you?"
GROUPS = ("Hispanic or Latino", "Protected veteran", "I do not wish to answer")
LINES = [{"n": 1, "text": "Built a clearance system for government clients: ethnicity, felony and terms records",
          "kind": "job", "not_done": False}]
JOB = ('<script type="application/ld+json">{{"@type":"JobPosting","title":"Engineer","hiringOrganization":'
       '{{"name":"{company}"}}}}</script><title>Engineer at {company}</title>')
FIRST = '<label for="first_name">First Name*</label><input id="first_name" required>'
BUILT = '<label for="w">Describe one zorp you built*</label><textarea id="w" required></textarea>'
CONTROLS = {
    "text": '<label for="q">{label}*</label><input id="q" required>',
    "textarea": '<label for="q">{label}*</label><textarea id="q" required></textarea>',
    "choice": ('<label for="q">{label}*</label><select id="q" required><option value="">Select</option>'
               "<option>Yes</option><option>No</option></select>"),
}


CASES = [(label, "choice", reading) for label in QUESTIONS for reading in ("unknown", "has_skill")] \
    + [("Do you hold a blorp security clearance?", box, reading)
       for box in ("text", "textarea") for reading in ("unknown", "has_skill")]


@pytest.mark.parametrize("label, control, reading", CASES)
def test_read_once_and_never_answered_by_the_ai(tmp_path, monkeypatch, label, control, reading):
    readings, worked_out = [], []

    def ask(**call):
        sent = json.loads(call["prompt"])
        if call["purpose"].startswith("essay"):
            worked_out.append(call["prompt"])
            if "items" in sent:
                return {"ok": [True] * len(sent["items"]), "private": [False] * len(sent["items"])}
            return {"drafts": [  # an AI that answers whatever it is asked, with a source that is really there
                {"q": q["q"], "choice": q["options"][0] if q.get("options") else None, "lines": [1],
                 "sentences": [{"text": "I built a clearance system for government clients.", "lines": [1]}]}
                for q in sent["questions"]]}
        if isinstance(sent, list):
            readings.append([wording for wording, _ in sent])
            return {"a": [0] * len(sent)}
        readings.append([q["label"] for q in sent["questions"]])
        answers = []
        for q in sent["questions"]:
            meaning = {"meaning": "unknown"}
            if reading == "has_skill" and "blorp" in q["label"].lower() and "zorp" not in q["label"]:
                meaning = {"meaning": "has_skill", "polarity": "positive", "detail": {
                    "parts": [QUESTIONS[label]], "need": "any", "degree": "none", "more": []}}
            answers.append({"n": q["n"], "meaning": meaning, "options": {}})
        return {"answers": answers}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: LINES)
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin", "cv_is_complete": True}
    person["skills"] = [{"name": word} for word in QUESTIONS.values()]
    home.save_profile(tmp_path, person)

    def visit(company, more):
        with open_page() as page:
            if label == BY_CHOICES:
                more = more.replace("<option>Yes</option><option>No</option>",
                                    "".join(f"<option>{group}</option>" for group in GROUPS))
            body = JOB.format(company=company) + f"<form>{FIRST}{more}<button>Submit application</button></form>"
            page.route("**/*", lambda r: r.fulfill(body=body, content_type="text/html"))
            end = agent.run(page, f"http://127.0.0.1:9/{company}/jobs/1", cache_dir=tmp_path / "cache",
                            runs_dir=tmp_path / "runs", profile_path=tmp_path / "profile.json", private=True)
            held = page.evaluate("() => (document.getElementById('q') || {}).value || ''")
        return end, held, read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0]

    visit("acme", "")  # the site is known from here
    readings.clear()
    worked_out.clear()
    for number in (1, 2, 3):
        end, held, lines = visit("globex", BUILT + CONTROLS[control].format(label=label))
        asked_now = [wording for batch in readings for wording in batch if "blorp" in wording.lower()]
        assert len(asked_now) == (1 if number == 1 else 0), readings  # read, and not bought again
        readings.clear()
        assert held == "" and end["outcome"] == "needs_person", (number, held, end["reason"])
        assert not any("blorp" in prompt.lower() for prompt in worked_out), "a sensitive question reached the work-out call"
        named = [q for q in view.summary(lines)["open"] if "blorp" in q["label"].lower()]
        assert [q["why"] for q in named] == ["This may be a legal or personal question, so I leave it to you"], named


@pytest.mark.parametrize("label, law_or_person", [
    ("*This is a hybrid role for our office in Athens. Are you currently based in this location?", False),
    ("Which team would you like to join?", False),
    ("Do you have practical fluency across the LLM ecosystem?", False),
    ("Are you a blorp government official?", True),
    ("Will you need a visa to work in the United States?", True),
    ("Do you hold a security clearance?", True),
])
def test_only_law_and_the_person_are_called_legal_or_personal(label, law_or_person):
    """Job words stand in SENSITIVE for another purpose; as a reason on the card they would not be true."""
    assert bool(LEGAL_OR_PERSONAL.search(label)) is law_or_person
