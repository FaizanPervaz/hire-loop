"""A whole form: the two skill questions and the place question the operator was asked are filled and say from where."""

import json

from hireloop import agent, cvlines
from hireloop.app import home, view
from hireloop.browser import open_page
from hireloop.runlog import read_run
from tests.test_cv import pdf
from tests.test_real_person import ROOT

CV = ["Experience", "Backend engineer, Brimco (2021 to 2024)", "- Built a WebSocket feed in Python",
      "Skills", "Python, TypeScript, PostgreSQL"]
ASKED = {"Do you have strong programming skills in Python and/or TypeScript/JavaScript?":
             ("has_skill", {"parts": ["Python", "TypeScript", "JavaScript"], "need": "any", "degree": "strong",
                            "more": []}),
         "Do you have experience with web APIs, WebSockets, or real-time data?":
             ("has_skill", {"parts": ["web APIs", "WebSockets", "real-time data"], "need": "any", "degree": "none",
                            "more": []}),
         "Do you have experience with Elixir?":
             ("has_skill", {"parts": ["Elixir"], "need": "any", "degree": "none", "more": []}),
         "Are you located in San Francisco, New York or London?":
             ("located_in", {"places": [{"name": "San Francisco", "country": "US"}, {"name": "New York", "country": "US"},
                                        {"name": "London", "country": "GB"}], "more": []})}
FORM = "<form>" + "".join(
    f'<fieldset><legend>{label}*</legend><label><input type="radio" name="q{n}" value="y" required> Yes</label>'
    f'<label><input type="radio" name="q{n}" value="n"> No</label></fieldset>' for n, label in enumerate(ASKED)
) + "<button>Submit application</button></form>"


def stand_in(monkeypatch, calls):
    def ask(**kwargs):
        calls.append(kwargs["purpose"])
        asked = json.loads(kwargs["prompt"])
        if kwargs["purpose"] == "cv_lines":
            return {"lines": [{"n": n, "kind": "job" if "Built" in text else "skills" if "," in text else "other",
                               "not_done": False} for n, text in asked]}
        answers = []
        for question in asked["questions"]:
            name, detail = ASKED[question["label"].rstrip(" *")]
            answers.append({"n": question["n"], "options": {"Yes": "yes", "No": "no"},
                            "meaning": {"meaning": name, "polarity": "positive", "detail": detail}})
        return {"answers": answers}

    monkeypatch.setattr(agent.ai, "ask", ask)


def apply(folder):
    before = set((folder / "runs").glob("*.jsonl"))
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache", profile_path=folder / "profile.json",
                  runs_dir=folder / "runs")
    [log] = set((folder / "runs").glob("*.jsonl")) - before
    return read_run(log)[0], log.read_text(encoding="utf-8")


def test_skills_are_proven_by_the_cv_and_the_place_by_where_they_live(tmp_path, monkeypatch):
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"] |= {"city": "Lahore", "country_of_residence": "PK"}
    data["skills"] = []
    home.save_profile(folder, data)
    pdf(folder / "cv.pdf", CV)
    calls = []
    stand_in(monkeypatch, calls)
    lines, raw = apply(folder)
    filled = {f["label"].rstrip(" *"): f for f in view.summary(lines)["filled"]}
    first, second, elixir, place = ASKED
    assert filled[first]["value"] == "Yes" and filled[second]["value"] == "Yes" and filled[place]["value"] == "No"
    assert elixir not in filled, "nothing shows it: never a Yes, and never a No"
    words = {line["n"]: line["text"] for line in cvlines.stored(folder)}
    assert [words[n] for n in filled[first]["cv_lines"]] == ["Built a WebSocket feed in Python"]
    assert "Built a WebSocket feed" not in raw, "the log holds the line number, not the words"
    assert sorted(calls) == ["cv_lines", "understand"]
    calls.clear()
    lines, _ = apply(folder)
    again = {f["label"].rstrip(" *"): f["value"] for f in view.summary(lines)["filled"]}
    assert again == {label: f["value"] for label, f in filled.items()} and calls == []
