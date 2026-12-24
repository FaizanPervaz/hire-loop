"""A number box gets one figure only when currency and period are certain (ini-51r.43, Ashby)."""

import json
from pathlib import Path

import pytest

from hireloop import agent, profile
from hireloop.browser import open_page
from hireloop.reader import read_fields

ROOT = Path(__file__).resolve().parents[1]
NAMED = ('<title>Join us</title><h1>Join us</h1>'
         '<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Join us",'
         '"hiringOrganization":{"@type":"Organization","name":"Acme Robotics"}}</script>')
YEARLY = {"min": 150000, "max": 180000, "currency": "USD", "period": "year"}


@pytest.mark.parametrize("choice,figure", [("lower", "150000"), ("middle", "165000"), ("upper", "180000"),
                                           (170000, "170000")])
def test_the_figure_is_the_one_the_person_chose(choice, figure):
    assert profile.salary_number(YEARLY, choice, "Expected annual salary (USD)", "US") == figure


@pytest.mark.parametrize("question,country,figure", [
    ("Expected salary per year in USD", "GB", "165000"),
    ("Expected yearly salary", "US", "165000"),
    ("Expected yearly salary ($)", "US", "165000"),
    ("Expected yearly salary (INR)", "US", None),
    ("Expected yearly salary", "IN", None),
    ("Expected yearly salary", None, None),
    ("Expected yearly salary ($)", "CA", None),
    ("Expected monthly salary (USD)", "US", "13750"),  # arch: a month is a year through twelve, said so
    ("Salary Expectations (USD)", "US", "165000"),  # arch: a yearly line goes where no period is named
    ("Expected yearly salary in USD or EUR", "US", None),
])
def test_anything_uncertain_is_left_for_the_person(question, country, figure):
    assert profile.salary_number(YEARLY, "middle", question, country) == figure


@pytest.mark.parametrize("salary,choice", [(YEARLY, None), (None, "middle"), ("150000 a year", "middle"),
                                           (YEARLY, "whatever")])
def test_with_no_range_or_no_choice_nothing_is_typed(salary, choice):
    assert profile.salary_number(salary, choice, "Expected annual salary (USD)", "US") is None


@pytest.mark.parametrize("help_text,typed", [("", ""), ("Yearly, in USD", "165000")])
def test_the_run_types_a_figure_or_leaves_the_number_box(tmp_path, help_text, typed):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"salary_expectation": YEARLY, "salary_single": "middle"}
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = (f'<form><label for="s">Salary expectations*</label><p id="h">{help_text}</p>'
            '<input id="s" type="number" aria-describedby="h" required>'
            "<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person, no_ai=True)
        assert page.locator("#s").input_value() == typed
    assert (end["outcome"] == "ready") is bool(typed)


def test_the_resume_autofill_box_is_not_a_field():
    with open_page() as page:
        page.set_content("""<div><div><h3>Autofill from resume</h3><p>Upload your resume here to autofill.</p>
          <input type="file" style="position:absolute;width:1px;height:1px;opacity:0"><button>Upload file</button></div></div>
          <div><label class="_required_x" for="cv">CV</label><div><input type="file" id="cv" required></div></div>""")
        assert [f.label for f in read_fields(page, company="Acme")] == ["CV"]


@pytest.mark.parametrize("typed,held", [("165000", "165000"), ("165,000", "165000"), ("165 000 GBP", "165000"),
                                        ("165.000", "165000"), ("150000-180000", ""), ("165k", ""), ("a lot", "")])
@pytest.mark.parametrize("label", ["Salary Expectations", "How many zorps a year"])
def test_the_number_the_person_typed_goes_into_a_number_box(tmp_path, monkeypatch, label, typed, held):
    """qa2: the figure typed on the app's card never reached Ashby's box."""
    # A label no rule reads is read once, as "unknown": the answer is the person's whatever the label means.
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"salary_expectation": YEARLY}
    data["answer_book"] = {f"{label.casefold()}|boards.greenhouse.io|acme robotics": typed}  # sure company
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = NAMED + (f'<form><label for="s">{label}*</label><p id="h">Please specify in GBP</p>'
                    '<input id="s" type="number" aria-describedby="h" required><button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        assert page.locator("#s").input_value() == held
    assert (end["outcome"] == "ready") is bool(held), end["reason"]


@pytest.mark.parametrize("named", [True, False], ids=["sure company", "no company named"])
def test_an_answer_under_the_old_company_word_is_never_typed(tmp_path, monkeypatch, named):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["answer_book"] = {"how many zorps a year|acme": "165000"}
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = (NAMED if named else "") + ('<form><label for="s">How many zorps a year*</label>'
                                      '<input id="s" type="number" required><button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        assert page.locator("#s").input_value() == ""
    assert end["outcome"] != "ready"


def test_a_range_is_never_run_together_in_a_box_that_takes_digits(tmp_path, monkeypatch):
    """A text box with inputmode="numeric", as seen on a public form: "150000-180000" became 15000018000."""
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "salary_expectation"}, "options": {}}
        for q in json.loads(kw["prompt"])["questions"]]})
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= {"salary_expectation": YEARLY}
    person = tmp_path / "profile.json"
    person.write_text(json.dumps(data), encoding="utf-8")
    form = ('<form><label for="s">Expected salary*</label><input id="s" type="text" inputmode="numeric" maxlength="12"'
            ' required oninput="this.value = this.value.replace(/\\D/g, \'\')"><button>Submit application</button></form>')
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=form, content_type="text/html"))
        end = agent.run(page, "https://boards.greenhouse.io/embed/job_app?for=acme&token=1", cache_dir=tmp_path / "c",
                        runs_dir=tmp_path / "r", profile_path=person)
        assert page.locator("#s").input_value() == ""
    assert end["outcome"] == "needs_person"
