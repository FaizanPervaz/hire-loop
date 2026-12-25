"""Saving the profile: any ordinary phone and country is taken, and one bad field loses nothing (ini-51r.43)."""

import json
import threading

import pytest

from hireloop.app import home, server, valid
from hireloop.browser import open_page


@pytest.mark.parametrize("name,code", [
    ("Pakistan", "PK"), ("Nigeria", "NG"), ("United States", "US"), ("U.S.A.", "US"), ("America", "US"),
    ("United Kingdom", "GB"), ("England", "GB"), ("India", "IN"), ("Bangladesh", "BD"), ("Sri Lanka", "LK"),
    ("Nepal", "NP"), ("Saudi Arabia", "SA"), ("UAE", "AE"), ("Qatar", "QA"), ("Turkey", "TR"), ("Türkiye", "TR"),
    ("Egypt", "EG"), ("Kenya", "KE"), ("Ghana", "GH"), ("South Africa", "ZA"), ("Ivory Coast", "CI"),
    ("Côte d'Ivoire", "CI"), ("South Korea", "KR"), ("Vietnam", "VN"), ("Russia", "RU"), ("Iran", "IR"),
    ("The Netherlands", "NL"), ("Czech Republic", "CZ"), ("Trinidad & Tobago", "TT"), ("Argentina", "AR"),
    ("Indonesia", "ID"), ("Philippines", "PH"), ("Malaysia", "MY"), ("Democratic Republic of the Congo", "CD"),
    ("pk", "PK"),
])
def test_a_country_by_its_usual_name(name, code):
    assert valid.country(name) == code


def test_every_country_code_has_a_name():
    assert valid.CODES == set(valid.NAMES.values())


@pytest.mark.parametrize("name", ["Atlantis", "xx", "", "Europe"])
def test_what_is_no_country_is_not_one(name):
    assert valid.country(name) is None


@pytest.mark.parametrize("phone", [
    "(206) 555-0147", "206-555-0147", "206.555.0147", "206 555 0147", "+1 (206) 555-0147", "+92 300 1234567",
    "+92-300-1234567", "0300 1234567", "(042) 111-222-333", "+44 (0)20 7946 0958", "0092 300 1234567",
    "+234 803 123 4567", "+49 30/901820", "+33 1 23 45 67 89", "+91 98765\u00a043210", "(+92) 300 1234567",
])
def test_a_phone_in_any_ordinary_writing(phone):
    assert valid.fixed("facts.phone", phone) == phone


@pytest.mark.parametrize("phone", ["call me", "12345", "+1 206 555 0147 ext five", "1" * 16, "206+555+0147"])
def test_what_is_no_phone_number(phone):
    assert valid.fixed("facts.phone", phone) is None


@pytest.fixture
def app(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    return server.App(folder, True)


def test_one_bad_field_never_loses_the_others(app):
    saved = app.put_profile({"facts.city": "Lahore", "facts.phone": "call me", "facts.country_of_residence": "Pakistan",
                             "facts.email": "nobody", "facts.first_name": "Robin"})
    values = home.values(app.profile())
    assert values["facts.city"] == "Lahore" and values["facts.country_of_residence"] == "PK"
    assert values["facts.first_name"] == "Robin"
    assert "facts.phone" not in values and "facts.email" not in values
    assert set(saved["refused"]) == {"facts.phone", "facts.email"}
    assert "Phone" in saved["refused"]["facts.phone"] and "call me" not in json.dumps(saved)


def test_a_field_that_does_not_exist_is_still_an_error(app):
    with pytest.raises(server.Problem):
        app.put_profile({"facts.nonsense": "1"})


def test_the_screen_marks_the_bad_field_keeps_the_text_and_saves_the_rest(app):
    running = server.serve(app)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    try:
        with open_page() as page:
            page.goto(f"http://127.0.0.1:{running.server_port}/#{app.token}")
            page.get_by_role("button", name="2. Your details").click()
            page.get_by_role("heading", name="Your details").wait_for()
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts

            def box(label):
                return page.locator(".row").filter(has=page.get_by_text(label, exact=True)).locator("input, textarea")

            box("Phone").fill("call me")
            box("City").fill("Lahore")
            box("Country").fill("Pakistan")
            page.get_by_role("button", name="Save", exact=True).click()
            page.locator(".refused").wait_for()
            assert box("Phone").input_value() == "call me" and "Phone" in page.locator(".refused").inner_text()
    finally:
        running.shutdown()
        running.server_close()
    values = home.values(app.profile())
    assert values["facts.city"] == "Lahore" and values["facts.country_of_residence"] == "PK"


def test_a_field_the_server_does_not_know_never_loses_the_rest(app):
    saved = app.put_profile({"facts.city": "Lahore", "work_status.DD.authorized": True})
    assert home.values(app.profile())["facts.city"] == "Lahore" and list(saved["refused"]) == ["work_status.DD.authorized"]


@pytest.mark.parametrize("typed,code", [("Germany", "DE"), ("UK", "GB"), ("Vietnam", "VN"), ("USA", "US"),
                                        ("UAE", "AE"), ("Turkey", "TR"), ("Pakistan", "PK")])
def test_adding_a_country_uses_the_servers_list_and_keeps_what_was_typed(app, typed, code):
    """arch: the browser's own names made Germany DD and UK stay UK; the button also threw away typed text."""
    running = server.serve(app)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    try:
        with open_page() as page:
            page.goto(f"http://127.0.0.1:{running.server_port}/#{app.token}")
            page.get_by_role("button", name="2. Your details").click()
            page.get_by_role("heading", name="Your details").wait_for()
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")  # rows in closed parts
            city = page.locator(".row").filter(has=page.get_by_text("City", exact=True)).locator("input")
            city.fill("Lahore")
            page.get_by_placeholder("Another country, e.g. Pakistan or PK").fill(typed)
            page.get_by_role("button", name="Add right to work for this country").click()
            page.locator(f'.row[data-path="work_status.{code}.authorized"]').first.wait_for()
            assert city.input_value() == "Lahore"
            page.get_by_role("button", name="Save", exact=True).click()
            page.wait_for_timeout(800)
    finally:
        running.shutdown()
        running.server_close()
    assert home.values(app.profile())["facts.city"] == "Lahore"
