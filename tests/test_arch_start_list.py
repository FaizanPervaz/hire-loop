"""arch: the one-press buttons change no answer the person already gave; the sponsorship statement does not reach home."""
from types import SimpleNamespace
import pytest
from hireloop import profile as profiles
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.types import Job, Meaning
from tests.test_app import app  # noqa: F401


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
