"""Whose answer is it: the app keeps one for a company only under the run's company key (RC2)."""

import time

import pytest

from hireloop.app import home, view
from tests.test_app import app  # noqa: F401  (fixtures)


def lines(key, box=False):
    start = {"event": "run_start", "job": {"company": "apply", "company_name": "Alpha Bank"}, "url": "u"}
    label = "I consent to Alpha Bank using my data" if box else "Why do you want to work here?"
    return [start | ({"answer_key": key} if key else {}),
            {"event": "step", "kind": "answer", "target": "q", "method": "skip", "ok": False,
             "detail": {"label": label, "required": True, "options": []}},
            {"event": "run_end", "outcome": "needs_person", "reason": "x"}]


def give(app, monkeypatch, key, box=False):
    job = {"id": "j1", "state": "open", "once": {"answer_book": {}, "agreed": {}}, "earlier": [], "run_id": "r",
           "link": "u"}
    lent = []
    monkeypatch.setattr(app, "job", lambda ident: job)
    monkeypatch.setattr(app.jobs, "lines", lambda j: lines(key, box=box))
    monkeypatch.setattr(app.jobs, "carry_on", lambda j, once: lent.append(once))
    home.save_profile(app.folder, home.new_profile(True))
    reply = app.answers("j1", [{"question": "q0", "value": "yes" if box else "I admire Alpha Bank"}])
    return reply["saved"][0]["saved"], app.profile(), lent[0]


def test_with_a_company_key_the_answer_is_kept_under_it_and_nothing_else(app, monkeypatch):
    where, profile, lent = give(app, monkeypatch, "jobs.alpha.test|alpha bank")
    assert where == "company" and list(profile["answer_book"]) == ["q|jobs.alpha.test|alpha bank"]
    assert list(lent["answer_book"]) == ["q|*run"]


@pytest.mark.parametrize("box", [False, True])
def test_without_a_sure_company_nothing_is_kept(app, monkeypatch, box):
    where, profile, lent = give(app, monkeypatch, None, box=box)
    assert where == "nothing" and not profile["answer_book"] and not profile.get("agreed")
    shown = view.summary(lines(None, box=box))["open"][0]
    assert shown["company_known"] is False and shown["keeps"] in ("nothing", "agreement")
    part = "agreed" if box else "answer_book"
    assert lent[part] and all(k.endswith("|*run") for k in lent[part])


def test_a_consent_is_kept_for_that_company_only(app, monkeypatch):
    _, profile, _ = give(app, monkeypatch, "jobs.alpha.test|alpha bank", box=True)
    assert list(profile["agreed"]) == ["i consent to {company} using my data|jobs.alpha.test|alpha bank"]


def test_what_was_lent_is_taken_back(app):
    home.save_profile(app.folder, home.new_profile(True))
    app.jobs._lend({"answer_book": {"q|*run": "x"}, "agreed": {"w|*run": "2026-01-05"}}, True)
    assert app.profile()["answer_book"] == {"q|*run": "x"} and app.profile()["agreed"] == {"w|*run": "2026-01-05"}
    app.jobs._lend({}, False)
    assert app.profile()["answer_book"] == {} and app.profile()["agreed"] == {}


@pytest.mark.parametrize("key, keeps", [("jobs.alpha.test|alpha bank", "profile"), (None, "nothing")])
def test_the_card_says_which_company_would_be_added_to_which_list(key, keeps):
    run = lines(key)
    run.insert(1, {"event": "step", "kind": "understand", "target": "q", "method": "rule",
                   "detail": {"meaning": "prior_employment", "polarity": "positive"}})
    [question] = view.summary(run)["open"]
    assert question["keeps"] == keeps
    assert ("Alpha Bank" in question.get("adds", "")) is (key is not None)


def test_screen_two_points_out_address_words_in_the_company_lists():
    from pathlib import Path

    from hireloop.app import server

    script = (Path(server.__file__).with_name("static") / "app.js").read_text(encoding="utf-8")
    assert '"j", "job", "jobs", "apply", "careers"' in script and "parts of web addresses" in script


@pytest.mark.parametrize("meaning", ["why_company", "why_role", "how_heard", "referral", "cover_letter",
                                     "preferred_office"])
def test_an_answer_about_one_company_never_goes_to_the_profile(meaning):
    assert view.keeps("Tell us", "k", (meaning, "rule"))[0] != "profile"


def test_what_a_killed_app_left_lent_is_cleared_before_the_next_run_even_when_nothing_is_lent(app):
    left = home.new_profile(True) | {"answer_book": {"q|*run": "x", "q|acme.test|acme": "y"}, "agreed": {"w|*run": "d"}}
    home.save_profile(app.folder, left)
    app.jobs._lend({"answer_book": {}, "agreed": {}}, True)
    assert app.profile()["answer_book"] == {"q|acme.test|acme": "y"} and app.profile()["agreed"] == {}


def test_only_an_application_that_lent_something_tells_the_run_to_take_it(app, monkeypatch):
    seen = []

    class Done:
        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get("lent", False))

        def poll(self):
            return 0

    app.jobs.start = Done
    home.save_profile(app.folder, home.new_profile(True))
    job = app.jobs.add("https://jobs.example.test/1")
    time.sleep(1)
    app.jobs.carry_on(job, {"answer_book": {"q|*run": "x"}, "agreed": {}})
    time.sleep(1.5)
    assert seen == [False, True]


def test_what_was_lent_is_taken_back_when_the_run_cannot_start(app):
    def broken(link, **told):
        raise OSError("no")

    app.jobs.start = broken
    home.save_profile(app.folder, home.new_profile(True))
    job = app.jobs.add("https://jobs.example.test/1")
    time.sleep(1)
    app.jobs.carry_on(job, {"answer_book": {"q|*run": "x"}, "agreed": {}})
    time.sleep(1.5)
    assert job["state"] == "could_not" and app.profile()["answer_book"] == {}


@pytest.mark.parametrize("changed, kept", [({}, True), ({"facts.city": "Boston"}, False),
                                           ({"facts.first_name": "Sam"}, True)])
def test_a_picked_place_is_forgotten_when_the_city_changes(app, changed, kept):
    home.save_profile(app.folder, home.apply(home.new_profile(True), {"facts.city": "Austin"}))
    job = {"once": {"answer_book": {"where|*run": "Austin, Texas"}, "agreed": {}},
           "belongs": {"where|*run": (home.PICK, home.basis(app.profile(), home.PICK))}}
    if changed:
        app.put_profile(changed)
    app.jobs._forget_stale(job)
    assert ("where|*run" in job["once"]["answer_book"]) is kept


def test_a_typed_answer_kept_in_the_profile_gives_way_to_a_later_change(app, monkeypatch):
    job = {"id": "j1", "state": "open", "once": {"answer_book": {}, "agreed": {}}, "earlier": [], "run_id": "r",
           "link": "u"}
    run = lines("a.test|alpha")
    run[1]["target"] = "city"
    run.insert(1, {"event": "step", "kind": "understand", "target": "city", "method": "rule",
                   "detail": {"meaning": "city"}})
    monkeypatch.setattr(app, "job", lambda ident: job)
    monkeypatch.setattr(app.jobs, "lines", lambda j: run)
    monkeypatch.setattr(app.jobs, "carry_on", lambda j, once: j["once"]["answer_book"].update(once["answer_book"]))
    home.save_profile(app.folder, home.new_profile(True))
    assert app.answers("j1", [{"question": "q0", "value": "Austin"}])["saved"][0]["saved"] == "profile"
    app.jobs._forget_stale(job)
    assert job["once"]["answer_book"] == {"city|*run": "Austin"}
    app.put_profile({"facts.city": "Boston"})
    app.jobs._forget_stale(job)
    assert job["once"]["answer_book"] == {}


def test_a_city_changed_before_the_answer_still_forgets_the_pick(app, monkeypatch):
    home.save_profile(app.folder, home.apply(home.new_profile(True), {"facts.city": "Austin"}))
    picked = lines("a.test|alpha")
    picked.insert(1, {"event": "step", "kind": "fill", "target": "where", "method": "type_then_pick", "ok": True,
                      "detail": {"label": "Where", "actual": "Austin, Texas"}})

    class Done:
        def __init__(self, *args, **kwargs):
            pass

        def poll(self):
            return 0

    app.jobs.start = Done
    job = app.jobs.add("https://jobs.example.test/1")
    time.sleep(1)  # the run started while the city was Austin
    monkeypatch.setattr(app.jobs, "lines", lambda j: picked)
    app.put_profile({"facts.city": "Seattle"})
    carried = {}
    monkeypatch.setattr(app.jobs, "carry_on", lambda j, once: j["once"]["answer_book"].update(once["answer_book"]))
    job["state"] = "open"
    app.answers(job["id"], [{"question": "q0", "value": "Blue"}])
    app.jobs._forget_stale(job)
    assert "where|*run" not in job["once"]["answer_book"] and job["once"]["answer_book"]["q|*run"] == "Blue"


def test_a_ready_run_still_says_that_the_form_had_no_place_for_a_cv():
    note = "This form has no place for a CV"
    shown = view.summary([{"event": "step", "kind": "read", "target": "cv", "method": "rule", "ok": True,
                           "detail": {"note": note}}, {"event": "run_end", "outcome": "ready"}])
    assert shown["state"] == "ready" and shown["notes"] == [note]


def test_the_site_may_have_something_only_when_something_was_put_in():
    fill = {"event": "step", "kind": "fill", "target": "cv", "method": "set_file", "ok": True, "detail": {}}
    end = {"event": "run_end", "outcome": "needs_person", "reason": "x"}
    assert view.summary([{"event": "run_start", "job": {}}, fill, end])["contact"] == "sent"
    assert view.summary([{"event": "run_start", "job": {}}, end])["contact"] == "opened"


def test_a_link_that_never_opened_says_nothing_was_sent():
    dead = {"event": "run_end", "outcome": "failed", "reason": "Error: Page.goto: net::ERR_NAME_NOT_RESOLVED"}
    assert view.summary([dead])["contact"] == "none" and view.summary([])["contact"] == "none"
    from pathlib import Path

    from hireloop.app import server

    script = (Path(server.__file__).with_name("static") / "app.js").read_text(encoding="utf-8")
    assert '"Nothing was opened, nothing was sent."' in script and script.count("may already have received") == 1


def test_a_company_called_run_keeps_its_saved_answers(app):
    home.save_profile(app.folder, home.new_profile(True) | {"answer_book": {"q|acme.test|run": "Blue"}})
    app.jobs._lend({"answer_book": {"q|*run": "x"}, "agreed": {}}, True)
    app.jobs._lend({}, False)
    assert app.profile()["answer_book"] == {"q|acme.test|run": "Blue"}


def test_an_application_over_several_rounds_tells_one_story(app, monkeypatch):
    base = {"company": "Acme", "site": "first", "tokens": 100, "ai_calls": 1, "seconds": 5, "cost_usd": 0.1,
            "tokens_known": True, "contact": "sent"}
    later = base | {"site": "known", "tokens": 7, "state": "working", "events": [], "now": "", "saving": None}
    monkeypatch.setattr(view, "summary", lambda lines: dict(later))
    job = {"id": "j1", "link": "u", "host": "h", "problem": None, "state": "ready", "run_id": "r2",
           "earlier": [base | {"run_id": "r1"}]}
    monkeypatch.setattr(app, "_applications", lambda: [
        {"run_id": "r2", "saving": None, "first_tokens": 107, "first_state": None}])
    shown = app.show(job)
    assert shown["site"] == "first" and shown["tokens"] == 107 and shown["rounds"] == 2
    assert shown["first_unfinished"] is False and shown["saving"] is None


def test_results_put_the_first_and_second_application_side_by_side():
    from hireloop.app.server import _pairs

    def row(link, tokens, state="ready", answered=()):
        return {"portal_id": 1, "portal": "Lever", "link": link, "company": "Acme", "state": state, "tokens": tokens,
                "cost_usd": 0.1, "seconds": 9, "answered": set(answered)}

    [pair] = _pairs([row("u1", 3000, answered=["City", "Salary"]), row("u1", 10), row("u2", 150)])
    assert pair["first"]["answers"] == 2 and pair["second"]["tokens"] == 150 and pair["less_ai"] == 95.0
    [unfinished] = _pairs([row("u1", 3000, state="open"), row("u2", 0)])
    assert unfinished["less_ai"] is None
    [alone] = _pairs([row("u1", 3000)])
    assert alone["second"] is None and alone["less_ai"] is None


@pytest.mark.parametrize("number, hint", [(True, "Type one number, with no currency sign."), (False, "")])
def test_a_box_that_takes_only_a_number_says_what_to_type(number, hint):
    run = lines("a.test|alpha")
    if number:
        run[1]["detail"]["number"] = True
    assert view.summary(run)["open"][0]["hint"] == hint
