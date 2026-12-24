"""arch: the one-press buttons change no answer the person already gave; the sponsorship statement does not reach home."""
from types import SimpleNamespace
import pytest
from hireloop import profile as profiles
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.types import Job, Meaning
from tests.test_app import app  # noqa: F401


def test_none_of_these_changes_nothing_already_said(app):
    app.put_profile({"facts.first_name": "Robin", "facts.noncompete": True, "facts.security_clearance": True,
                     "consents.marketing_opt_in": True})
    with open_page() as page:
        page.goto(f"{app.url}/#{app.token}")
        page.get_by_role("button", name="2. Your details").click()
        page.get_by_role("button", name="None of these are true for me").click()
        page.get_by_role("button", name="Take the usual agreements").click()
        page.get_by_role("button", name="Save", exact=True).click()
        page.get_by_text("Saved.").wait_for()
    kept = home.values(app.profile())
    assert (kept["facts.noncompete"], kept["facts.security_clearance"], kept["consents.marketing_opt_in"]) == (True, True, True)


@pytest.mark.parametrize("citizen, country, right", [(["PK"], "PK", "no"), (["DE"], "FR", None), (["PK"], "US", "yes")],
                         ids=["at home", "within the EU", "elsewhere"])
def test_the_statement_about_sponsorship_does_not_reach_where_they_may_work(tmp_path, citizen, country, right):
    folder = homes = home.resolve(str(tmp_path / "home"))
    data = home.apply(home.new_profile(True), {"facts.citizenship": citizen, "facts.sponsorship_elsewhere": True})
    home.save_profile(folder, data)
    person = profiles.load(folder / "profile.json")
    fields = Job.__dataclass_fields__
    job = Job(**({"url": "u", "site_type": "x", "company": "c", "job_id": "1"} | {k: country for k in ("country",) if k in fields}))
    said = person._work(Meaning("needs_sponsorship", country="JOB", when="now", polarity="positive"), job)
    assert getattr(said, "canonical", None) == right, said
