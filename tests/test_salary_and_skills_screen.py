"""What the details screen asks and takes: the salary by slider or typed, and skills one line each."""

import pytest

from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)


def stored(path, value):
    return home.values(home.apply(home.new_profile(True), {path: value}))[path]


def salary(low, high="", currency="PKR", period="year"):
    return stored("facts.salary_expectation", {"min": low, "max": high, "currency": currency, "period": period})


@pytest.mark.parametrize("typed, figure", [
    ("150k", 150_000), ("150K", 150_000), ("1.5 lakh", 150_000), ("12 lacs", 1_200_000), ("2 crore", 20_000_000),
    ("1.5m", 1_500_000), ("1,500,000", 1_500_000), ("1,50,000", 150_000), ("90000", 90_000), (90000, 90_000),
])
def test_an_amount_is_taken_as_people_write_it(typed, figure):
    assert salary(typed, typed) == {"min": figure, "max": figure, "currency": "PKR", "period": "year"}


def test_one_amount_alone_is_both_ends():
    assert salary("150k")["max"] == 150_000 and salary("", "150k")["min"] == 150_000


@pytest.mark.parametrize("low, high", [("lots", "lots"), ("150.000", "150.000"), ("5", "1"), ("", ""), ("-3", "4")])
def test_an_amount_that_could_be_misread_is_refused_with_an_example(low, high):
    with pytest.raises(home.Refused, match="For example: 40000 to 60000 USD per year"):
        salary(low, high)


def names(lines):
    return [(s["name"], s["years"]) for s in stored("skills", lines)]


@pytest.mark.parametrize("line, kept", [
    ("AWS (S3, EC2, Lambda)", [("AWS (S3, EC2, Lambda)", None)]),
    ("AWS (S3, EC2, Lambda): 4", [("AWS (S3, EC2, Lambda)", 4)]),
    ("Python: 5, R: 3 years", [("Python", 5), ("R", 3)]),
    ("Ratio 1:2", [("Ratio 1:2", None)]),
    ("C/C++, CI/CD", [("C/C++", None), ("CI/CD", None)]),
    ("Python:5yrs", [("Python", 5)]),
])
def test_a_skill_line_is_read_whole(line, kept):
    assert names([line]) == kept


@pytest.mark.parametrize("line", ["Python: five", "Python: 3.5", "Python: 200"])
def test_years_that_are_not_a_number_of_years_are_refused_not_dropped(line):
    with pytest.raises(home.Refused, match="For example: Python: 5"):
        names([line])


def test_the_screen_asks_what_you_want_and_takes_what_is_typed(app):
    app.put_profile({"facts.country_of_residence": "PK", "skills": ["AWS (S3, EC2, Lambda)"]})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.locator("section.ask").wait_for()
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts
        money = page.locator(".money").first
        money.wait_for()
        assert money.is_visible(), "not inside the closed fold"
        assert money.locator("select").first.input_value() == "PKR"
        low, high = money.locator("input[type=text]").nth(0), money.locator("input[type=text]").nth(1)
        money.locator("select").nth(1).select_option("year")
        low.fill("12 lakh")
        high.fill("2 crore")  # past what a slider made for dollars could hold
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
        kept = home.values(app.profile())
        assert kept["facts.salary_expectation"] == {"min": 1_200_000, "max": 20_000_000, "currency": "PKR",
                                                    "period": "year"}
        assert [s["name"] for s in kept["skills"]] == ["AWS (S3, EC2, Lambda)"]
        # Opened and saved again, nothing is cut or snapped to a step.
        app.put_profile({"facts.salary_expectation": {"min": 1_234_567, "max": 900_000_000, "currency": "PKR",
                                                      "period": "year"}})
        page.get_by_role("button", name="2. Your details").click()
        page.locator("section.ask").wait_for()
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts
        money.wait_for()
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    assert home.values(app.profile())["facts.salary_expectation"]["min"] == 1_234_567
    assert home.values(app.profile())["facts.salary_expectation"]["max"] == 900_000_000


def test_on_the_screen_a_refused_skill_line_is_said_and_stays_typed(app):
    app.put_profile({"skills": ["AWS (S3, EC2, Lambda)", "Ratio 1:2"]})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.locator("section.ask").wait_for()
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts
        box = page.locator(".row").filter(has_text="Skills, with years").locator("textarea")
        box.fill("AWS (S3, EC2, Lambda)\nRatio 1:2\nPython: five")
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("For example: Python: 5").wait_for()
        assert "Python: five" in box.input_value()
    assert [s["name"] for s in home.values(app.profile())["skills"]] == ["AWS (S3, EC2, Lambda)", "Ratio 1:2"]


# arch M1, M3: one table for the server and for the screen, so that they cannot read an amount two ways.
AMOUNTS = [
    ("1,5 lakh", "PKR", 150_000), ("1,5m", "USD", 1_500_000), ("2,5 crore", "INR", 25_000_000),
    ("40,5k", "USD", 40_500), ("1,50,000", "PKR", 150_000), ("1,500,000", "USD", 1_500_000),
    ("1 500 000", "USD", 1_500_000), ("1.5 lakh", "PKR", 150_000), ("150000", "PKR", 150_000),
    ("PKR 150,000", "PKR", 150_000), ("150,000 PKR", "PKR", 150_000), ("Rs 150000", "PKR", 150_000),
    ("Rs. 1,5 lakh", "INR", 150_000), ("$90k", "USD", 90_000), ("$90k", "CAD", 90_000), ("€ 60,000", "EUR", 60_000),
    ("£45k", "GBP", 45_000), ("₹12 lakh", "INR", 1_200_000),
    ("1,50", "PKR", None), ("1,500 lakh", "PKR", None), ("1,5,0k", "PKR", None), ("1.5,0 lakh", "PKR", None),
    ("150.000", "PKR", None), ("PKR 150,000", "USD", None), ("$90k", "PKR", None), ("£45k", "USD", None),
    ("1.5L", "PKR", None), ("12 LPA", "INR", None), ("lots", "USD", None), ("-5", "USD", None),
]


@pytest.mark.parametrize("typed, currency, figure", AMOUNTS)
def test_the_server_reads_an_amount_one_way_or_refuses(typed, currency, figure):
    if figure is None:
        with pytest.raises(home.Refused, match="For example: "):
            salary(typed, typed, currency)
    else:
        assert salary(typed, typed, currency)["min"] == figure


def test_another_currency_than_the_chosen_one_is_named():
    with pytest.raises(home.Refused, match="you chose USD"):
        salary("PKR 150,000", "", "USD")


def test_the_screen_reads_as_the_server_does_and_says_what_it_understood(app):
    app.put_profile({"facts.country_of_residence": "PK"})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.locator("section.ask").wait_for()
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts
        money = page.locator(".money").first
        money.wait_for()
        for typed, currency, figure in AMOUNTS:
            assert page.evaluate("([t, c]) => amount(t, c)", [typed, currency]) == figure, (typed, currency)
        low, high = money.locator("input[type=text]").nth(0), money.locator("input[type=text]").nth(1)
        money.locator("select").nth(1).select_option("year")
        low.fill("1,5 lakh")
        money.get_by_text("= 150,000 PKR per year").wait_for()
        high.fill("2 lakh")
        money.get_by_text("= 150,000 to 200,000 PKR per year").wait_for()
        high.fill("2 lakhz")
        money.get_by_text("Not understood").wait_for()
