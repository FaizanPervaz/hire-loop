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
    return salary.text_for(facts, question, country)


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
        assert "for a job in Pakistan; 60,000 to 80,000 USD per year" in page.locator("#t").input_value()  # no place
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


# arch U1: a unit that is only mentioned divides nothing, and one not understood never lets the full number through.
@pytest.mark.parametrize("question", [
    "Annual salary in PKR. Full amount, not in lakhs", "Annual salary in USD. Do not enter it in thousands",
    "Annual salary in PKR (e.g. 1200000 for 12 lakhs)", "Annual salary in USD. Millions of people use our product",
    "Annual salary in USD (000s)", "Annual salary in USD, in 1,000s", "Annual salary in PKR, exact figure in lakhs",
])
def test_a_unit_in_doubt_leaves_the_box_empty(question):
    assert number(question, "PK" if "PKR" in question else "US") is None


# super: with no place known the app chooses nothing for the person.
@pytest.mark.parametrize("question, facts, figure, words", [
    ("Expected annual salary", FACTS, None, "3,000,000 to 4,000,000 PKR per year for a job in Pakistan; "
                                           "60,000 to 80,000 USD per year for a job in another country"),
    ("Expected annual salary (USD)", FACTS, "60000", "60,000 to 80,000 USD per year"),
    ("Expected annual salary (PKR)", FACTS, "3000000", "3,000,000 to 4,000,000 PKR per year"),
    ("Expected annual salary (EUR)", FACTS, None, "3,000,000 to 4,000,000 PKR per year for a job in Pakistan; "
                                                  "60,000 to 80,000 USD per year for a job in another country"),
    ("Expected annual salary (USD)", FACTS | {"salary_other_range": USD | {"min": 70000}}, None,  # two in USD
     "3,000,000 to 4,000,000 PKR per year for a job in Pakistan; 60,000 to 80,000 USD per year for a job in another "
     "country"),
])
def test_with_no_place_known_only_a_currency_of_one_line_decides(question, facts, figure, words):
    assert number(question, None, facts) == figure and text(question, None, facts) == words


def test_nothing_in_the_currency_asked_still_tells_a_text_box_what_was_given():
    both = ("3,000,000 to 4,000,000 PKR per year for a job in Pakistan; 60,000 to 80,000 USD per year for a job in "
            "another country")
    assert text("Expected annual salary (EUR)", None) == both and number("Expected annual salary (EUR)", None) is None
    one = {"country_of_residence": "PK", "salary_range": PKR}
    assert text("Expected annual salary (EUR)", None, one) == "3,000,000 to 4,000,000 PKR per year"


def test_money_the_posting_speaks_of_asks_nothing(tmp_path, monkeypatch):
    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "salary_expectation"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"] |= {"country_of_residence": "PK", "salary_expectation": PKR, "salary_abroad": USD,
                      "salary_single": "lower"}
    data["facts"].pop("salary_other", None)
    home.save_profile(folder, data)
    body = ('<script type="application/ld+json">{"@type":"JobPosting","title":"Engineer","description":'
            '"We raised $20 million and give a learning budget of EUR 500.","hiringOrganization":{"name":"Acme"}}'
            '</script><form><label for="n">Expected annual salary*</label><input id="n" type="number" required>'
            "<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache",
                  profile_path=folder / "profile.json", runs_dir=folder / "runs")
        assert page.locator("#n").input_value() == ""


def test_the_text_box_is_left_and_named_when_nothing_decides(tmp_path, monkeypatch):
    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "salary_expectation"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"] |= {"country_of_residence": "PK", "salary_expectation": PKR, "salary_abroad": USD}
    data["facts"].pop("salary_other", None)
    home.save_profile(folder, data)
    body = ('<form><label for="t">Salary expectations in your words*</label><input id="t" required>'
            "<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache",
                        profile_path=folder / "profile.json", runs_dir=folder / "runs")
        assert page.locator("#t").input_value() == (
            "3,000,000 to 4,000,000 PKR per year for a job in Pakistan; 60,000 to 80,000 USD per year for a job in "
            "another country")


# arch P1-P3: a person in the US with two amounts in USD, and no place known.
US = {"country_of_residence": "US", "salary_range": USD | {"min": 150000, "max": 150000},
      "salary_abroad_range": USD | {"min": 90000, "max": 90000}}


@pytest.mark.parametrize("question", ["Desired salary", "Desired salary in USD"])
def test_two_amounts_that_could_be_meant_are_both_written_and_never_one_in_a_number_box(question):
    both = "150,000 USD per year for a job in United States; 90,000 USD per year for a job in another country"
    assert salary.text_for(US, question, None) == both and number(question, None, US) is None
    assert salary.text_for(US, question, "US") == "150,000 USD per year"
    assert number(question, "US", US) == "150000"


def test_the_reason_says_that_there_are_two():
    assert "two amounts in USD" in salary.missing(US, "Desired salary in USD", None)


def test_one_line_is_that_one_in_a_text_box_and_only_with_the_currency_in_a_number_box():
    one = {"country_of_residence": "PK", "salary_range": PKR}
    assert salary.text_for(one, "Desired salary", None) == "3,000,000 to 4,000,000 PKR per year"
    assert number("Desired salary", None, one) is None and number("Desired salary (PKR)", None, one) == "3000000"


def test_a_box_too_short_is_left_empty_and_named(tmp_path, monkeypatch):
    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "salary_expectation"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    folder = home.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["facts"] |= {"country_of_residence": "PK", "salary_expectation": PKR, "salary_abroad": USD}
    data["facts"].pop("salary_other", None)
    home.save_profile(folder, data)
    body = ('<form><label for="t">Salary expectations in your words*</label><input id="t" maxlength="40" required>'
            "<button>Submit application</button></form>")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache",
                        profile_path=folder / "profile.json", runs_dir=folder / "runs")
        assert page.locator("#t").input_value() == ""
    assert "without being cut" in str(end["reason"])
