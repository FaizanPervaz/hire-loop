"""Findings from reading the next release (ini-51r.43): brackets, addresses, and a new company on a known system."""

import json

import pytest

from hireloop import agent, meanings, profile as profiles
from hireloop.browser import open_page
from hireloop.places import same_address
from hireloop.text import normalise
from hireloop.types import Field, Option

YES_NO = (Option("Yes"), Option("No"))


def read(label):
    field = Field(key=normalise(label, ""), label=label, control="radio", required=True, options=YES_NO)
    return [m.meaning for m in meanings.propose(field, "")]


@pytest.mark.parametrize("label", ["Are you authorized to work in the US (in a year)?",
                                   "Will you need visa sponsorship to work in the US (in a year)?",
                                   "Are you willing to relocate (in a month)?"])
def test_a_bracket_that_says_when_is_never_put_aside(label):
    assert read(label) == []


def test_a_bracket_that_names_the_unit_of_pay_is(label="Salary expectation (USD per year)"):
    assert read(label) == ["salary_expectation"]


HOME = "100 Main Street, Springfield, Illinois 62701, United States"


@pytest.mark.parametrize("offered,same", [
    ("100 Main St, Springfield, IL 62701, USA", True), ("100 Main St, Springfield, IL, USA", True),
    ("100 Main St, Springfield, MA, USA", False), ("100 Main Street, Springfield Gardens, NY, USA", False)])
def test_the_same_street_in_another_state_or_town_is_another_address(offered, same):
    assert same_address(offered, HOME) is same


def test_an_address_names_the_country_not_its_code(tmp_path):
    data = {"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {}, "answer_book": {},
            "facts": {"street": "12 Mall Road", "city": "Lahore", "state": "Punjab", "postal_code": "54000",
                      "country_of_residence": "PK"}}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")
    assert profiles.load(tmp_path / "p.json")._address().text.endswith("Pakistan")


@pytest.mark.parametrize("second,called", [("beta", True), ("alpha", False)])
def test_only_at_a_company_already_known_a_new_question_waits_for_the_person(tmp_path, monkeypatch, second, called):
    """The person is asked something anyway. At a NEW company the one short call is still made: what it reads
    serves every later form. At the same company it is not."""
    asked = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        asked.append(sent)
        return {"a": [0] * len(sent)} if isinstance(sent, list) else {"answers": []}
    monkeypatch.setattr(agent.ai, "ask", ask)
    data = {"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {}, "answer_book": {},
            "facts": {"first_name": "Robin"}}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")

    def form(*labels):
        boxes = "".join(f'<label for="q{n}">{x}*</label><input id="q{n}" required>' for n, x in enumerate(labels))
        return ('<form><label for="first_name">First name*</label><input id="first_name" required>'
                f"{boxes}<button>Submit application</button></form>")
    with open_page() as page:
        for company, job, body in (("alpha", 1, form("Favourite tool")),
                                   (second, 2, form("Would you need a visa for Canada", "What is your address of residence"))):
            asked.clear()
            page.unroute_all()
            page.route("**/*", lambda route, _request, body=body: route.fulfill(body=body, content_type="text/html"))
            agent.run(page, f"https://jobs.lever.co/{company}/{job}/apply", cache_dir=tmp_path / "c",
                      runs_dir=tmp_path / "r", profile_path=tmp_path / "p.json")
    assert bool(asked) is called
