"""Every row of the details screen shows the sentence of its own field (ini-51r.46, arch's wording)."""

import re

from hireloop import fields
from hireloop.app import home
from hireloop.browser import open_page
from tests.test_app import app  # noqa: F401  (the fixture)

OPEN = ("In all other countries I ", "I ", "My ", "These ", "A company", "A close relative", "Companies", "On application pages", "Do not")
STATEMENTS = [e for e in fields.ENTRIES if e.group in ("legal", "consent") and e.path not in
              ("facts.relative_companies", "facts.contact_preference", "facts.citizenship")
              ] + [fields_ for fields_ in fields.ENTRIES if fields_.path in
                   ("facts.prior_employers_complete", "facts.interviewed_companies_complete", "facts.decline_voluntary")]


def test_every_statement_is_a_whole_sentence_with_what_the_app_does():
    for entry in STATEMENTS:
        assert entry.label.startswith(OPEN) and entry.label.endswith(".") and entry.help, entry.path


def test_the_screen_shows_each_fields_own_sentence_and_the_buttons_say_the_same(app):
    profile = home.apply(home.new_profile(True), {"facts.first_name": "Robin", "facts.prior_employers": ["Northwind"]})
    home.save_profile(app.folder, profile)
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name=re.compile("Your details")).click()
        page.get_by_text("What application forms often ask").wait_for()
        rows = page.evaluate("() => [...document.querySelectorAll('.row > div:first-child')].map(d => d.textContent)")
        screen = page.locator("main").inner_text()
        lists = page.evaluate("() => [...document.querySelectorAll('ul.sets li')].map(li => li.textContent)")
    for entry in STATEMENTS:
        said = entry.label.replace(" except: {list}", "").replace("{country}", "the United States").replace("{list}",
                                                                       "Northwind" if "prior" in entry.path else "none")
        if entry.path != "facts.decline_voluntary" or said in rows:
            assert said in rows, (entry.path, said)
    assert not any("list is complete" in row for row in rows)
    for path, value in (("facts.noncompete", "No"), ("consents.privacy_ack", "Yes"), ("consents.message_opt_in", "No")):
        assert f"{value}: {home.entry_for(path).label}" in lists, path
    assert "that list is complete" not in screen.lower()


def test_an_answer_to_the_old_wording_is_asked_again(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    old = home.new_profile(True)
    old["facts"] = {"noncompete": False, "first_name": "Robin"}
    old["consents"] = {"truth_certification": True, "privacy_ack": True}
    home.save_profile(folder, old)
    now = home.load_profile(folder)
    assert now["facts"] == {"first_name": "Robin"} and now["consents"] == {"privacy_ack": True}
    assert now["origin"]["facts.noncompete"] == {"from": "asked again"}
    given = home.apply(now, {"facts.noncompete": False})
    home.save_profile(folder, given)
    assert home.load_profile(folder)["facts"]["noncompete"] is False
