"""The bead's check: two invented people at the same kind of system, and nothing of one in anything of the other."""

import json

import pytest

from hireloop import agent, people, shared
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_real_person import ROOT

A = ("Zelphira", "Quorvane", "zelphira.quorvane@example.com", "Quillby")
POSTED = ('<script type="application/ld+json">{"@type":"JobPosting","hiringOrganization":{"name":"COMPANY"}}'
          "</script>")
FORM = (POSTED + '<form id="application-form"><label for="full_name">Full name*</label>'
        '<input id="full_name" name="full_name" required><label for="email">Email*</label>'
        '<input id="email" name="email" type="email" required><label for="q">Marsh bird corner*</label>'
        '<input id="q" name="question_1" required><button>Submit application</button></form>')


def person(root, marker=None):
    ident = people.add(root, "Sam")["id"]
    folder = people.folder(root, ident)
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8")) | {"id": ident}
    if marker:
        first, last, email, city = marker
        data["facts"] |= {"first_name": first, "last_name": last, "full_name": f"{first} {last}",
                          "preferred_name": first, "email": email, "city": city}
    (folder / "profile.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def apply(root, folder, company, monkeypatch, form=FORM):
    """One run; returns everything it sent, asked the AI, logged and would show."""
    sent, asked = [], []

    def ask(**kwargs):
        asked.append(kwargs["prompt"])
        prompt = json.loads(kwargs["prompt"])
        if isinstance(prompt, list):
            return {"a": [0] * len(prompt)}
        return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in prompt["questions"]]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    url = f"https://job-boards.greenhouse.io/{company.lower()}/jobs/1"
    before = set((folder / "runs").glob("*.jsonl"))
    with open_page() as page:
        page.on("request", lambda request: sent.append(f"{request.url} {request.post_data or ''}"))
        page.context.route("**/*", lambda route: route.fulfill(
            body=form.replace("COMPANY", company), content_type="text/html"))
        agent.run(page, url, cache_dir=folder / "cache", profile_path=folder / "profile.json",
                  runs_dir=folder / "runs", shared_dir=root / people.SHARED)
    [log] = set((folder / "runs").glob("*.jsonl")) - before
    lines = read_run(log)[0]
    return lines, " ".join([*sent, *asked, log.read_text(encoding="utf-8"), json.dumps(view.summary(lines))])


@pytest.mark.parametrize("company", ["Acme", "Borealis"])
def test_nothing_of_the_first_person_reaches_the_second(tmp_path, monkeypatch, company):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    root = people.resolve_root(str(tmp_path / "root"))
    first, second = person(root, A), person(root)
    _, of_a = apply(root, first, "Acme", monkeypatch)
    assert all(marker in of_a for marker in A[:3]), "the run of A shows nothing of A, so this proves nothing"
    lines, of_b = apply(root, second, company, monkeypatch)
    start = next(x for x in lines if x.get("event") == "run_start")
    assert start["known_from"] == "this PC", "nothing was shared, so this proves nothing"
    common = (root / people.SHARED / shared.FILE).read_text(encoding="utf-8")
    for marker in A:
        assert marker.lower() not in (of_b + common).lower(), marker
    assert "acme" not in common.lower()
    if company != "Acme":
        assert "acme" not in of_b.lower()
    assert home.load_profile(second)["id"] == second.name


def test_a_failure_of_sharing_is_not_said_as_lost_learning(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    root = people.resolve_root(str(tmp_path / "root"))
    first = person(root, A)

    def fail(*args, **kwargs):
        raise OSError("no room")

    monkeypatch.setattr(shared, "publish", fail)
    lines, _ = apply(root, first, "Acme", monkeypatch)
    said = json.dumps(view.summary(lines))
    assert "I could not save" not in said
    assert any("nothing shared with other people" in x.get("message", "") for x in lines)


def test_the_guard_on_what_is_learned_holds_for_an_invented_person_too(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    root = people.resolve_root(str(tmp_path / "root"))
    first = person(root, A)
    # Not required, so that the run reads the whole form and records its keys.
    form = FORM.replace("Marsh bird corner*", f"{A[0]}, your marsh bird corner").replace('name="question_1" required', 'name="question_1"')
    apply(root, first, "Acme", monkeypatch, form)
    listed = list(first.rglob("questions.json"))  # what the portal asked, kept beside the run
    learned = " ".join(p.read_text(encoding="utf-8") for p in [*(first / "cache").rglob("*.json"), *listed]).lower()
    assert listed and "full name" in learned, "nothing was learned, so this proves nothing"
    assert A[0].lower() not in learned
