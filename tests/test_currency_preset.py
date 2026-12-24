"""The currency follows the country the person lives in; with no country nothing is chosen for them."""

from playwright.sync_api import expect

from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (fixtures)


def screen(page, app):
    page.goto(f"{app.url}/#{app.token}")
    page.get_by_role("button", name="2. Your details").click()
    money = page.locator(".money").first
    money.wait_for()
    currency, period = money.locator("select").nth(0), money.locator("select").nth(1)
    country = page.locator(".row").filter(has_text="two letters, for example Pakistan").locator("input")
    return money, currency, period, country


def test_no_country_presets_nothing_and_the_amount_waits_for_a_choice(app):
    app.put_profile({"facts.first_name": "Robin"})
    with open_page() as page:
        money, currency, period, _ = screen(page, app)
        assert currency.input_value() == "" and period.input_value() == ""
        money.locator("input[type=text]").nth(0).fill("150000")
        money.get_by_text("Choose a currency and per year or month").wait_for()
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Choose the currency and per year or per month").wait_for()
    assert "facts.salary_expectation" not in home.values(app.profile())


def test_a_country_typed_on_the_same_screen_picks_the_currency_and_never_overrides_a_choice(app):
    app.put_profile({"facts.first_name": "Robin"})
    with open_page() as page:
        money, currency, period, country = screen(page, app)
        country.fill("Pakistan")
        expect(currency).to_have_value("PKR")
        assert period.input_value() == "", "year or month is never chosen for them"
        country.fill("Germany")
        expect(currency).to_have_value("EUR")
        country.fill("Brazil")  # a country we name no currency for: nothing, never dollars
        expect(currency).to_have_value("")
        currency.select_option("GBP")
        country.fill("India")
        page.wait_for_timeout(700)
        assert currency.input_value() == "GBP"


def test_a_country_read_from_the_cv_picks_it_too(app):
    app.cv = app.cv | {"state": "done", "found": [{"path": "facts.country_of_residence", "value": "PK",
                                                    "quote": "Lahore, Pakistan"}]}
    app.put_profile({"facts.first_name": "Robin"})
    with open_page() as page:
        _, currency, _, _ = screen(page, app)
        assert currency.input_value() == "PKR"


def test_a_saved_salary_stays_as_the_person_gave_it(app):
    app.put_profile({"facts.country_of_residence": "PK",
                     "facts.salary_expectation": {"min": 5000, "max": 6000, "currency": "USD", "period": "month"}})
    with open_page() as page:
        _, currency, period, country = screen(page, app)
        assert (currency.input_value(), period.input_value()) == ("USD", "month")
