"""Company name and job country of Lever and Ashby pages, as the pages state them."""

import pytest

from hireloop import agent
from tests.test_agent import page, serve  # noqa: F401  (fixtures)

LEVER = """<title>PointClickCare - Canada- Jr Software Engineer</title>
<div class="posting-categories"><div class="sort-by-time posting-category location">PLACE</div></div>"""
ASHBY = """<title>Senior Product Engineer @ LiveKit</title>
<div class="_section_x"><h2>Location</h2><p>PLACE</p></div><div><h2>Type</h2><p>Full time</p></div>"""


@pytest.mark.parametrize("site, body, place, company, country", [
    ("lever", LEVER, "Austin, TX", "PointClickCare", "US"),
    ("lever", LEVER, "Remote or Mississauga", "PointClickCare", None),
    ("ashby", ASHBY, "San Francisco, CA (Hybrid)", "LiveKit", "US"),
    ("ashby", ASHBY, "North America; EMEA; San Francisco, CA (Hybrid)", "LiveKit", None),
])
def test_company_and_country_are_read_from_the_page(page, site, body, place, company, country):
    serve(page, body.replace("PLACE", place))
    page.goto("https://jobs.example.test/x")
    name, listed = agent.stated_on_page(page.main_frame, site)
    assert (name, listed, agent.country_of(listed)) == (company, place, country)


def test_a_page_that_states_neither_gives_neither(page):
    serve(page, "<title>Apply</title><p>Location: Austin, TX</p>")
    page.goto("https://jobs.example.test/x")
    assert agent.stated_on_page(page.main_frame, "lever") == (None, "")
