"""arch: what is kept stays true for the next job, and is asked again when something new is there to answer from."""
import json
from hireloop import agent, worked
from hireloop.app import home
from hireloop.browser import open_page

REC = '<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"%s","hiringOrganization":{"@type":"Organization","name":"Acme"}}</script>'
FORM = '<form><label for="first_name">First Name*</label><input id="first_name" required><label for="w">%s*</label>%s<button>Submit application</button></form>'
AREA = '<textarea id="w" required></textarea>'
YES_NO = '<select id="w" required><option value="">Select</option><option>Yes</option><option>No</option></select>'


def visits(tmp_path, monkeypatch, steps, question, box, meaning, writes):
    folder = home.resolve(str(tmp_path / "home"))
    calls, got = [], []

    def ask(**k):
        sent = json.loads(k["prompt"])
        calls.append(k["purpose"])
        if k["purpose"] == "understand":
            if isinstance(sent, list):
                return {"a": [0] * len(sent)}
            return {"answers": [{"n": q["n"], "meaning": {"meaning": meaning, "country": None, "when": None, "polarity": "positive" if meaning == "custom" else None,
                                                          "employer": None}, "options": {}} for q in sent["questions"]]}
        if "items" in sent:
            return {"ok": [True] * len(sent["items"]), "private": [False] * len(sent["items"]), "near": [[]] * len(sent["items"])}
        return {"drafts": writes(sent)}
    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda *a: [{"n": 0, "text": "Made a small website for a bakery with HTML", "kind": "project", "not_done": False}])
    for title, says, facts in steps:
        kept = home.load_profile(folder) or home.new_profile(True)
        home.save_profile(folder, home.apply(kept, {"facts.first_name": "Robin"} | facts))
        calls.clear()
        with open_page() as page:
            html = REC % title + f"<title>{title} at Acme</title><h1>{title}</h1><p>{says}</p>" + FORM % (question, box)
            page.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html"))
            agent.run(page, f"http://127.0.0.1:9/jobs/{title.replace(' ', '-')}", cache_dir=folder / "cache", runs_dir=folder / "runs",
                      profile_path=folder / "profile.json", private=True)
            got.append((page.input_value("#w"), [c for c in calls if c.startswith("essay")]))
    return got


def interest(sent):
    for words in ("designs streaming services", "leads the support desk"):
        if words in sent["job_page"]["text"]:
            return [{"q": sent["questions"][0]["q"], "sentences": [{"text": f"What interests me is that the role {words}.", "job": [words]}]}]
    return []


def test_the_first_jobs_role_does_not_stand_in_the_second_application(tmp_path, monkeypatch):
    got = visits(tmp_path, monkeypatch, [("Engineer", "This role designs streaming services.", {}), ("Lead", "This role leads the support desk.", {})],
                 "Why do you want to work here?", AREA, "why_company", interest)
    assert "streaming" in got[0][0] and "streaming" not in got[1][0], got


def test_nothing_known_is_asked_again_when_the_page_says_more(tmp_path, monkeypatch):
    got = visits(tmp_path, monkeypatch, [("Engineer", "Apply now.", {}), ("Engineer", "This role designs streaming services.", {})],
                 "Why do you want to work here?", AREA, "why_company", interest)
    assert got[0][0] == "" and "streaming" in got[1][0], got


def test_a_no_does_not_outlive_the_skill_that_is_added(tmp_path, monkeypatch):
    def no(sent):
        return [] if "Rust" in str(sent["details"].get("skills")) else [
            {"q": sent["questions"][0]["q"], "choice": "No", "details": ["cv_is_complete"]}]
    got = visits(tmp_path, monkeypatch, [("Engineer", "x", {"facts.cv_is_complete": True, "skills": ["Python"]}),
                                         ("Engineer", "x", {"skills": ["Python", "Rust"]})],
                 "Have you ever shipped Rust code to users?", YES_NO, "custom", no)
    assert got[0][0] == "No" and got[1][0] != "No", got


def test_the_same_form_again_costs_nothing(tmp_path, monkeypatch):
    got = visits(tmp_path, monkeypatch, [("Engineer", "This role designs streaming services.", {})] * 2,
                 "Why do you want to work here?", AREA, "why_company", interest)
    assert got[0][1] and not got[1][1] and got[0][0] == got[1][0], got


def test_a_kept_text_too_long_for_this_box_is_asked_again_and_two_runs_both_keep(tmp_path):
    """arch K4 and K5."""
    lines = [{"n": 0, "text": "Made a website", "kind": "project", "not_done": False}]
    answer = {"text": "Made a website for a bakery.", "used_lines": ["Made a website"], "used_details": [], "page": False}
    first, second = (worked.Memory(tmp_path, lines, {}, "host|acme") for _ in range(2))  # both opened before either saved
    first.keep("One", [], False, answer)
    second.keep("Two", [], False, answer)
    first.save()
    second.save()
    later = worked.Memory(tmp_path, lines, {}, "host|acme")
    assert later.recall("One", []) == answer and later.recall("Two", []) == answer
    assert later.recall("One", [], limit=10) is None and later.recall("One", [], limit=500) == answer
