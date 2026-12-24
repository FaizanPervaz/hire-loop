"""'I confirm my answers are true' is ticked only on a form where the app wrote and worked out nothing
(ini-51r.46, arch's wording): else it would certify texts the person has not read."""

import json

from hireloop import agent
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop import summary

REC = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Engineer",'
       '"hiringOrganization":{"@type":"Organization","name":"Acme"}}</script>')
TRUE = "I certify that the information I have given in this application is true and complete."
BOX = '<label><input type="checkbox" id="t" required>{}*</label>'
ESSAY = '<label for="w">Why do you want to work here?*</label><textarea id="w" required></textarea>'


def run(tmp_path, monkeypatch, inner):
    folder = home.resolve(str(tmp_path / "home"))
    facts = home.apply(home.new_profile(True), {"facts.first_name": "Robin", "consents.truth_certification": True})
    home.save_profile(folder, facts)

    def ask(**k):
        sent = json.loads(k["prompt"])
        if k["purpose"] == "understand":
            if isinstance(sent, list):
                return {"a": [0] * len(sent)}
            return {"answers": [{"n": q["n"], "options": {}, "meaning": {
                "meaning": "why_company" if "Why" in q["label"] else "truth_certification", "country": None,
                "when": None, "polarity": "positive", "employer": None}} for q in sent["questions"]]}
        if "items" in sent:
            return {"ok": [True] * len(sent["items"]), "private": [False] * len(sent["items"])}
        return {"drafts": [{"q": sent["questions"][0]["q"], "sentences": [
            {"text": "What interests me is that the role designs streaming services.",
             "job": ["designs streaming services"]}]}]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda *a: [
        {"n": 0, "text": "Made a small website for a bakery with HTML", "kind": "project", "not_done": False}])
    html = (REC + "<title>Engineer at Acme</title><p>This role designs streaming services.</p><form><label for='f'>"
            f"First Name*</label><input id='f' required>{inner}<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/jobs/1", cache_dir=folder / "cache", runs_dir=folder / "runs",
                        profile_path=folder / "profile.json", private=True)
        ticked = page.is_checked("#t")
    steps = [x for x in read_run(folder / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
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
