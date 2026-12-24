"""A "No" by "my CV is complete" only where no line of the CV comes near the thing asked (ini-51r.46, arch's rule).

E2E: "Have you owned a website project end-to-end?" was answered No for a person who had built a web front end.
"""

import json

import pytest

from hireloop import drafts, worked

CV = ["Built the web front end of a booking site as web developer at Northwind", "Ran the services in Docker",
      "Studied physics at university", "Answered guests at the reception of a hotel",
      "Wrote the menu pages for a cafe"]
LINES = [{"n": n, "text": text, "kind": "job", "not_done": False} for n, text in enumerate(CV)]
CLOSED = {"cv_is_complete": True}
JOB = {"company": "Acme", "text": "We look for a developer who owns our site."}
# (question, what a writer that always denies says, the CV line that comes near or None)
WORDINGS = [
    ("Have you owned a website project end-to-end?", "No", 0),
    ("Have you led a web project?", "No", 0),
    ("Have you been responsible for a site from start to finish?", "No", 0),
    ("Have you ever shipped something customers book with?", "No", 0),
    ("Do you have experience dealing with customers?", "No", 3),
    ("Have you worked in hospitality?", "No", 3),
    ("Have you written content for a website?", "I have not written content for a website.", 4),
    ("Have you deployed software in containers?", "I have never done that.", 1),
    ("Have you done any scientific study?", "No", 2),
    ("Tell us whether you designed user interfaces.", "I have not designed user interfaces.", 0),
    ("Have you used Kubernetes?", "No", None),
    ("Are you a registered nurse?", "No", None),
    ("Have you managed a budget?", "No", None),
    ("Do you hold a pilot's licence?", "No", None),
    ("Have you written Rust?", "I have not written Rust.", None),
]


def entry(question, said):
    return {"q": 0, "question": question, "required": True, "limit": None, "about_company": False,
            "options": ["Yes", "No"] if said == "No" else [], "short": said != "No"}


def standin(monkeypatch, said, near):
    def ask(**call):
        sent = json.loads(call["prompt"])
        if "items" in sent:
            return {"ok": [True] * len(sent["items"]), "private": [False] * len(sent["items"]),
                    "near": [near for _ in sent["items"]]}
        denial = {"choice": "No", "details": ["cv_is_complete"], "lines": [], "job": []} if said == "No" else \
            {"sentences": [{"text": said, "details": ["cv_is_complete"], "lines": [], "job": []}]}
        return {"drafts": [{"q": 0} | denial]}

    monkeypatch.setattr(drafts.ai, "ask", ask)


class Log:
    def write(self, *args, **kwargs):
        pass


@pytest.mark.parametrize("question,said,line", WORDINGS)
def test_a_denial_stands_only_where_no_line_comes_near(monkeypatch, question, said, line):
    standin(monkeypatch, said, [] if line is None else [line])
    close = {}
    found = drafts.write(LINES, JOB, [entry(question, said)], Log(), CLOSED, close=close)
    if line is None:
        assert found[0]["text"] == said and not close
    else:
        assert 0 not in found and close == {0: CV[line]}, found


@pytest.mark.parametrize("near", [None, "0", [], [[0], [1]]])
def test_an_unclear_near_answers_nothing(monkeypatch, near):
    standin(monkeypatch, "No", [])

    def ask(**call):
        sent = json.loads(call["prompt"])
        if "items" in sent:
            return {"ok": [True], "private": [False]} | ({} if near is None else {"near": near})
        return {"drafts": [{"q": 0, "choice": "No", "details": ["cv_is_complete"], "lines": [], "job": []}]}

    monkeypatch.setattr(drafts.ai, "ask", ask)
    assert drafts.write(LINES, JOB, [entry(*WORDINGS[0][:2])], Log(), CLOSED) == {}


def test_the_near_line_is_remembered_for_the_next_visit(tmp_path):
    memory = worked.Memory(tmp_path, LINES, CLOSED, "job", "company", "page")
    memory.keep("q?", ["Yes", "No"], False, None, near=CV[0])
    memory.save()
    again = worked.Memory(tmp_path, LINES, CLOSED, "job", "company", "page")
    assert again.recall("q?", ["Yes", "No"]) == {"near": CV[0]}


def test_the_card_names_the_near_line_and_the_log_does_not(tmp_path, monkeypatch):
    from hireloop import agent
    from hireloop.app import home, server, view
    from hireloop.browser import open_page
    from hireloop.runlog import read_run

    folder = home.resolve(str(tmp_path / "home"))
    home.save_profile(folder, home.apply(home.new_profile(True), {"facts.first_name": "Robin", "facts.cv_is_complete": True}))

    def ask(**call):
        sent = json.loads(call["prompt"])
        if call["purpose"] == "understand":
            if isinstance(sent, list):
                return {"a": [0] * len(sent)}
            return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "custom", "country": None, "when": None,
                                 "polarity": "positive", "employer": None}} for q in sent["questions"]]}
        if "items" in sent:
            return {"ok": [True], "private": [False], "near": [[0]]}
        return {"drafts": [{"q": sent["questions"][0]["q"], "choice": "No", "details": ["cv_is_complete"],
                            "lines": [], "job": []}]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda *a: LINES)
    html = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Developer",'
            '"hiringOrganization":{"@type":"Organization","name":"Acme"}}</script><title>Developer at Acme</title><form>'
            "<label for='f'>First Name*</label><input id='f' required><fieldset><legend>Have you owned a website project "
            "end-to-end?*</legend><label><input type='radio' name='r' id='yes' required>Yes</label><label><input "
            "type='radio' name='r' id='no'>No</label></fieldset><button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/jobs/1", cache_dir=folder / "cache", runs_dir=folder / "runs",
                        profile_path=folder / "profile.json", private=True)
        assert not page.is_checked("#no") and not page.is_checked("#yes")
    log = folder / "runs" / f"{end['run_id']}.jsonl"
    assert CV[0] not in log.read_text(encoding="utf-8")
    app = server.App(folder, True)
    shown = view.summary(read_run(log)[0]) | {"run_id": end["run_id"], "state": "open", "filled": []}
    monkeypatch.setattr(app.jobs, "show", lambda job, after: shown)
    monkeypatch.setattr(app, "_applications", lambda: [])
    why = [q["why"] for q in app.show({})["open"] if "website project" in q["label"]]
    assert why == [f"Your CV comes near this, but does not say it: “{CV[0]}”. For you to answer."], why


def test_a_held_back_no_costs_nothing_at_the_next_job_and_company(tmp_path):
    """qa2's gate on H4: kept for one job address only, so every new job paid two calls for it again."""
    first = worked.Memory(tmp_path, LINES, CLOSED, "page:acme/1", "page:acme/1", "page one")
    first.keep("q?", ["Yes", "No"], False, None, near=CV[0])
    first.save()
    later = worked.Memory(tmp_path, LINES, CLOSED, "page:beta/4", "page:beta/4", "page four")
    assert later.recall("q?", ["Yes", "No"]) == {"near": CV[0]}
    changed = worked.Memory(tmp_path, LINES[1:], CLOSED, "page:beta/4", "page:beta/4", "page four")
    assert changed.recall("q?", ["Yes", "No"]) is None  # another CV: the line may be gone


def test_nothing_known_is_not_asked_again_at_the_next_job_unless_about_the_company(tmp_path):
    first = worked.Memory(tmp_path, LINES, CLOSED, "page:acme/1", "page:acme/1", "page one")
    first.keep("plain?", [], False, None)
    first.keep("why us?", [], True, None)
    first.save()
    later = worked.Memory(tmp_path, LINES, CLOSED, "page:acme/1", "page:acme/1", "other words")
    assert later.recall("plain?", []) == {} and later.recall("why us?", []) is None
    elsewhere = worked.Memory(tmp_path, LINES, CLOSED, "page:beta/4", "page:beta/4", "page four")
    assert elsewhere.recall("plain?", []) == {} and elsewhere.recall("why us?", []) is None


def test_an_entry_kept_in_the_older_form_is_asked_again_not_a_crash(tmp_path):
    """arch W1: a folder used with H4 holds "nothing" with "near" and no "all"; recall ended in a KeyError."""
    old = worked.Memory(tmp_path, LINES, CLOSED, "page:acme/1", "page:acme/1", "page one")
    old.new[worked._key("q?", [], "*")] = {"nothing": "x", "near": CV[0]}
    old.save()
    assert worked.Memory(tmp_path, LINES, CLOSED, "page:acme/1", "page:acme/1", "page one").recall("q?", []) is None
