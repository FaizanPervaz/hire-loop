"""'I confirm my answers are true' is ticked only on a form where the app wrote and worked out nothing
(ini-51r.46, arch's wording): else it would certify texts the person has not read."""

import json

import pytest

from hireloop import agent
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop import summary

REC = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Engineer",'
       '"hiringOrganization":{"@type":"Organization","name":"Acme"}}</script>')
TRUE = "I certify that the information I have given in this application is true and complete."
BOX = '<label><input type="checkbox" id="t" required>{}*</label>'
ESSAY = '<label for="w">Why do you want to work here?*</label><textarea id="w" required></textarea>'


LAST: list = []


def run(tmp_path, monkeypatch, inner, more=None, agreed=None, button="Submit application", means="truth_certification"):
    folder = home.resolve(str(tmp_path / "home"))
    facts = home.apply(home.new_profile(True), {"facts.first_name": "Robin", "consents.truth_certification": True} | (more or {}))
    facts["agreed"] = agreed or {}
    home.save_profile(folder, facts)

    def ask(**k):
        sent = json.loads(k["prompt"])
        if k["purpose"] == "understand":
            if isinstance(sent, list):
                return {"a": [0] * len(sent)}
            return {"answers": [{"n": q["n"], "options": {}, "meaning": {
                "meaning": "why_company" if "Why" in q["label"] else means, "country": None,
                "when": None, "polarity": "positive",
                "employer": "other" if means == "noncompete" else None}} for q in sent["questions"]]}
        if "items" in sent:
            return {"ok": [True] * len(sent["items"]), "private": [False] * len(sent["items"])}
        return {"drafts": [{"q": sent["questions"][0]["q"], "sentences": [
            {"text": "What interests me is that the role designs streaming services.",
             "job": ["designs streaming services"]}]}]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda *a: [
        {"n": 0, "text": "Made a small website for a bakery with HTML", "kind": "project", "not_done": False}])
    html = (REC + "<title>Engineer at Acme</title><p>This role designs streaming services.</p><form><label for='f'>"
            f"First Name*</label><input id='f' required>{inner}<button>{button}</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/jobs/1", cache_dir=folder / "cache", runs_dir=folder / "runs",
                        profile_path=folder / "profile.json", private=True)
        ticked = page.is_checked("#t") if page.locator("#t").count() else page.is_checked("#no")
    steps = [x for x in read_run(folder / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    LAST[:] = steps
    return ticked, end, "\n".join(summary.lines(steps))


def test_ticked_where_nothing_was_written(tmp_path, monkeypatch):
    ticked, end, _ = run(tmp_path, monkeypatch, BOX.format(TRUE))
    assert ticked and end["outcome"] == "ready", end["reason"]


def test_left_for_the_person_where_a_text_was_written(tmp_path, monkeypatch):
    ticked, end, text = run(tmp_path, monkeypatch, BOX.format(TRUE) + ESSAY)
    assert not ticked and end["outcome"] == "needs_person", end["reason"]
    assert "I certify" in end["reason"], end["reason"]


def test_a_box_that_says_written_by_me_without_ai_is_never_ticked(tmp_path, monkeypatch):
    ticked, end, _ = run(tmp_path, monkeypatch,
                         BOX.format("I confirm that this application was written by me, without AI, and is true"))
    assert not ticked and end["outcome"] == "needs_person", end["reason"]


def test_a_box_that_appears_after_the_first_pass_is_seen_before_anything_is_certified(tmp_path, monkeypatch):
    later = ("<div id='more'></div><script>document.getElementById('f').addEventListener('input', () => "
             "setTimeout(() => { if (!document.getElementById('w')) document.getElementById('more').innerHTML = "
             + json.dumps(ESSAY) + " }, 0))</script>")
    ticked, end, _ = run(tmp_path, monkeypatch, BOX.format(TRUE) + later)
    assert not ticked, end["reason"]


def test_an_optional_box_left_for_the_person_is_named_too(tmp_path, monkeypatch):
    ticked, _, text = run(tmp_path, monkeypatch, BOX.format(TRUE).replace(" required", "").replace("*", "") + ESSAY)
    card = view.summary(LAST)
    assert not ticked and [q for q in card["open"] if "I certify" in q["label"] and "tick it yourself" in q["why"]], card["open"]


def test_with_another_page_to_follow_it_is_left_and_says_so(tmp_path, monkeypatch):
    ticked, end, _ = run(tmp_path, monkeypatch, BOX.format(TRUE), button="Next")
    assert not ticked and "Another page follows" in end["reason"], end["reason"]


def yes_no(question):
    return (f"<fieldset><legend>{question}*</legend><label><input type='radio' name='r' id='yes' required>Yes</label>"
            "<label><input type='radio' name='r' id='no'>No</label></fieldset>")


@pytest.mark.parametrize("meaning,question", [
    ("noncompete", "Are you subject to a non-compete, non-solicit or other agreement with your employer?"),
])
def test_a_no_to_the_narrower_sentence_does_not_answer_a_wider_question(tmp_path, monkeypatch, meaning, question):
    ticked, _, _ = run(tmp_path, monkeypatch, yes_no(question), more={f"facts.{meaning}": False}, means=meaning)
    assert not ticked, "No was chosen"


@pytest.mark.parametrize("meaning,question", [
    ("noncompete", "Are you subject to a non-compete agreement?"),
])
def test_the_narrow_question_still_gets_its_no(tmp_path, monkeypatch, meaning, question):
    chosen, _, text = run(tmp_path, monkeypatch, yes_no(question), more={f"facts.{meaning}": False}, means=meaning)
    assert chosen, text


@pytest.mark.parametrize("question", [
    "Can you work in the US without visa assistance?",
    "Can you perform the essential functions of this job without assistance?",
])
def test_without_assistance_in_a_plain_question_is_not_taken_for_without_ai(question):
    assert not agent.own_work_box(question, "radio", "work_authorized")
    assert not agent.own_work_box(question, "radio", "unknown")


def test_a_box_that_certifies_own_work_is_one():
    assert agent.own_work_box("I certify I completed this without any assistance", "checkbox", "truth_certification")


def test_which_boxes_certify():
    assert agent.certifies("The information I have provided is accurate") and agent.certifies(TRUE)
    assert not agent.certifies("I have read the privacy notice")
    assert agent.own_work_box("I confirm that I wrote this application without AI", "checkbox", "unknown")
