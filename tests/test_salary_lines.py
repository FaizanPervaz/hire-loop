"""arch's salary rule: two lines, the currency the form asks for wins when the person gave it, nothing is converted."""

import json

import pytest

from hireloop import agent, salary
from hireloop.app import home
from hireloop.browser import open_page
from tests.test_real_person import ROOT

PKR = {"min": 3000000, "max": 4000000, "currency": "PKR", "period": "year"}
USD = {"min": 60000, "max": 80000, "currency": "USD", "period": "year"}
FACTS = {"country_of_residence": "PK", "salary_range": PKR, "salary_abroad_range": USD}


def number(question, country, facts=FACTS, choice="lower"):
    found = salary.figure(facts, choice, question, country)
    return found and found[0]


def text(question, country, facts=FACTS):
    line = salary.line_for(facts, question, country, figure=False)
    return line and salary.said(line)


@pytest.mark.parametrize("question, country, expected", [
    ("Salary expectations (EUR), per year", "DE", None),
    ("Salary expectations (USD), per year", "DE", "60000"),
    ("Expected yearly salary", "DE", None),  # arch S2: a bare 60000 would be read there as euros
    ("Expected yearly salary", "PK", "3000000"),
    ("Expected yearly salary in PKR", "DE", "3000000"),
    ("Expected yearly salary, Rs", "PK", "3000000"),
    ("Expected yearly salary in rupees", None, "3000000"),
    ("Expected yearly salary in rupees", "US", None),
    ("Expected yearly salary ($)", "CA", None),
    ("Expected yearly salary", None, None),
    ("Expected monthly salary (USD)", "US", "5000"),
    ("Desired salary (USD)", "US", "60000"),
    ("Expected net salary per year (USD)", "US", None),
    ("Expected salary per hour (USD)", "US", None),
    ("Salary Expectations. Please specify in EUR", "DE", None),
])
def test_the_one_figure_or_none(question, country, expected):
    assert number(question, country) == expected


def test_what_was_done_is_said():
    assert salary.figure(FACTS, "lower", "Monthly salary (USD)", "US")[1] == "worked out from your amount per year"
    assert "no period" in salary.figure(FACTS, "lower", "Desired salary (USD)", "US")[1]


def test_a_monthly_amount_is_never_read_as_a_yearly_one():
    facts = {"country_of_residence": "PK", "salary_range": PKR | {"min": 300000, "period": "month"}}
    assert number("Desired salary (PKR)", "PK", facts) is None
    assert number("Yearly salary (PKR)", "PK", facts) == "3600000"


def test_without_a_choice_only_a_minimum_takes_the_lowest():
    assert number("Expected yearly salary (USD)", "DE", choice=None) is None
    assert number("Minimum yearly salary (USD)", "DE", choice=None) == "60000"


def test_a_text_box_says_the_amount_with_its_currency():
    assert text("Salary expectations (EUR)", "DE") == "60,000 to 80,000 USD per year"
    assert text("Salary expectations (USD)", "PK") == "60,000 to 80,000 USD per year"
    assert text("Salary expectations", "PK") == "3,000,000 to 4,000,000 PKR per year"


def test_one_currency_list_serves_screen_and_forms():
    assert {"PKR", "AED", "SAR", "NPR", "LKR"} <= set(salary.CODES)
    for code in salary.CODES:
        assert code in salary.named(f"Salary in {code}", "US", {}), code
        assert home.apply(home.new_profile(True), {"facts.salary_abroad": {"min": "5", "max": "6", "currency": code,
                                                                            "period": "year"}})


FORM = ('<form><label for="n">Salary Expectations, please specify in EUR*</label><input id="n" type="number" required>'
        '<label for="t">Salary expectations in your words*</label><input id="t" required>'
        "<button>Submit application</button></form>")


def test_a_run_leaves_the_euro_number_box_empty_and_names_it(tmp_path, monkeypatch):
    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "salary_expectation"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"].pop("salary_other", None)
    data["facts"] |= {"country_of_residence": "PK", "salary_expectation": PKR, "salary_abroad": USD,
                      "salary_single": "lower"}
    home.save_profile(folder, data)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache",
                        profile_path=folder / "profile.json", runs_dir=folder / "runs")
        assert page.locator("#n").input_value() == ""
        assert page.locator("#t").input_value() == "60,000 to 80,000 USD per year"  # abroad, said with its currency
    assert "you gave no amount in EUR" in str(end["reason"])


def test_the_work_out_call_never_answers_a_salary():
    class Field:
        control, label, help, options, options_complete = "text", "Desired compensation", "", (), True

    for meaning in ("salary_expectation", "unknown"):
        assert agent.Run.may_work_out(None, Field(), meaning) is False
    assert "salary_expectation" not in agent._TOLD


# arch S1, S2 and super: a unit the form names divides inside the same currency; a bare number only in the currency of
# the job's country.
@pytest.mark.parametrize("question, country, expected", [
    ("Expected annual salary (in lakhs)", "PK", "30"), ("Expected CTC in LPA", "PK", "30"),
    ("Annual salary in thousands (USD)", "US", "60"), ("Expected annual salary (k)", "PK", "3000"),
    ("Annual salary in USD, in millions", "US", None),  # 0.06 is not a number people write
    ("Annual salary in crores", "PK", None), ("Annual salary in lakhs, in thousands", "PK", None),
    ("Monthly salary in lakhs (PKR)", "PK", "2.5"),
    ("Expected annual salary", "DE", None), ("Expected annual salary", "US", "60000"),
])
def test_a_unit_and_a_form_that_names_no_currency(question, country, expected):
    assert number(question, country) == expected


def test_a_box_with_no_currency_says_which_is_missing():
    assert "names no currency" in salary.missing(FACTS, "Expected annual salary", "DE")


@pytest.mark.parametrize("label, control, worked_out", [
    ("Why do you want to work on Google Pay?", "textarea", True),
    ("A project where you had to pay attention to detail", "textarea", True),
    ("What pay do you expect?", "textarea", False), ("Desired compensation", "textarea", False),
    ("Pay rate", "text", False),
])
def test_the_word_pay_alone_blocks_no_long_text(label, control, worked_out):
    class Field:
        help, options, options_complete = "", (), True

    Field.label, Field.control = label, control
    assert agent.Run.may_work_out(None, Field(), "unknown") is worked_out
