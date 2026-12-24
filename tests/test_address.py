"""The person's street address: built from what they gave, and picked from a search only when it is the same one."""

from dataclasses import replace
from pathlib import Path

import pytest

from hireloop.places import queries, same_address
from hireloop.profile import MissingFact, load
from hireloop.types import Job, Meaning

ME = load(Path(__file__).resolve().parents[1] / "profiles" / "test.json")
JOB = Job("u", "greenhouse", "acme", "1", "US", "Acme")
MINE = "1 Market Street, San Francisco, California 94105, United States"
# as a public form offered them
SEEN = ["1 Market St, San Francisco CA 94105-1301, United States", "1 S Market St, San Jose CA 95113-1772, United States",
        "1 N Market St, San Jose CA 95113-1207, United States"]


def test_exactly_the_persons_own_address_among_those_offered():
    assert [a for a in SEEN if same_address(a, MINE)] == SEEN[:1]


@pytest.mark.parametrize("offered", [
    "10 Market St, San Francisco CA 94105, United States", "1 Market Ave, San Francisco CA 94105, United States",
    "1 S Market St, San Francisco CA 94105, United States", "1 Market St, South San Francisco CA 94080, United States",
    "1 Market St, San Francisco CA 94103, United States", "1 Market St, San Francisco, Cordoba, Argentina", "",
])
def test_another_address_is_never_the_same(offered):
    assert not same_address(offered, MINE)


def test_the_address_is_made_of_the_facts_the_person_gave():
    me = replace(ME, facts=ME.facts | {"street": "1 Market Street", "city": "San Francisco", "state": "California",
                                       "postal_code": "94105", "country_of_residence": "US"})
    assert me.answer(Meaning("address"), JOB).text == MINE
    assert isinstance(replace(me, facts={k: v for k, v in me.facts.items() if k != "street"})
                      .answer(Meaning("address"), JOB), MissingFact)
    assert queries(MINE)[:2] == ["1 Market Street, San Francisco", "1 Market Street"]
