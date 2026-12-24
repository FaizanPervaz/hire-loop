"""An address is built in the form of its country, and only the same address is ever picked (arch Y2, Y3)."""

import json

import pytest

from hireloop import profile as profiles
from hireloop.browser import open_page
from hireloop.controls import Controls
from hireloop.places import is_address, same_address

# (facts, the line built from them, the same place as a list might write it)
CITIES = [
    ({"street": "12 Jinnah Avenue", "city": "Islamabad", "state": "Islamabad Capital Territory", "postal_code": "44000",
      "country_of_residence": "PK"},
     "12 Jinnah Avenue, Islamabad, Islamabad Capital Territory 44000, Pakistan", "12 Jinnah Ave, Islamabad 44000, Pakistan"),
    ({"street": "221 Baker Street", "city": "London", "postal_code": "NW1 6XE", "country_of_residence": "GB"},
     "221 Baker Street, London, NW1 6XE, United Kingdom", "221 Baker St, London NW1 6XE, UK"),
    ({"street": "Friedrichstrasse 100", "city": "Berlin", "state": "BE", "postal_code": "10117", "country_of_residence": "DE"},
     "Friedrichstrasse 100, Berlin, 10117, Germany", "Friedrichstrasse 100, 10117 Berlin, Germany"),
    ({"street": "100 Century Avenue", "city": "Shanghai", "state": "Shanghai", "postal_code": "200120",
      "country_of_residence": "CN"},
     "100 Century Avenue, Shanghai, Shanghai 200120, China", "100 Century Ave, Shanghai, China"),
    ({"street": "1 Market Street", "city": "San Francisco", "state": "California", "postal_code": "94105",
      "country_of_residence": "US"},
     "1 Market Street, San Francisco, California 94105, United States",
     "1 Market St, San Francisco CA 94105-1301, United States"),
]


@pytest.mark.parametrize("facts,line,offered", CITIES, ids=[c[0]["city"] for c in CITIES])
def test_built_in_the_form_of_its_country_and_found_again(tmp_path, facts, line, offered):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "answer_book": {}, "facts": facts}), encoding="utf-8")
    assert profiles.load(path)._address().text == line
    assert is_address(line) and same_address(offered, line)
    others = [o for _, _, o in CITIES if o != offered]
    assert not any(same_address(other, line) for other in others)


HOME = "100 Main Street, Springfield, Illinois 62701, United States"


@pytest.mark.parametrize("offered,same", [
    ("100 Main St, Springfield, IL 62701, USA", True), ("100 Main St, Springfield, IL, USA", True),
    ("100 Main St, Chatham, IL 62701, USA", True),  # the same postcode
    ("100 Main St, Springfield, MA, USA", False), ("100 Main Street, Springfield Gardens, NY, USA", False),
    ("100 Main St, Springfield, IL 62702, USA", False), ("101 Main St, Springfield, IL 62701, USA", False),
    ("Main Street, Springfield, IL 62701, USA", False), ("100 Main St", False),
    ("100 Main St, Springfield, IL 62701", False),  # no country named
])
def test_only_the_same_address(offered, same):
    assert same_address(offered, HOME) is same


def test_a_town_named_like_a_state_does_not_stand_for_it():
    mine = "1 Main Street, Delaware, Ohio, United States"
    assert same_address("1 Main St, Delaware, OH, USA", mine)
    assert not same_address("1 Main St, Delaware, PA, USA", mine)


def test_the_wait_ends_when_the_box_holds_the_same_place_in_the_sites_spelling():
    import time
    body = """<input id="a" role="combobox" aria-controls="l" aria-expanded="true"><ul id="l" role="listbox"></ul>
<script>a.oninput = () => l.innerHTML = '<li role=option>San Francisco, CA, United States</li>';
l.onclick = () => { l.innerHTML = ''; setTimeout(() => a.value = 'San Francisco, California, United States', 300); };</script>"""
    with open_page() as page:
        page.set_content(body)
        started = time.monotonic()
        Controls(page).type_then_pick_place([{"by": "id", "value": "a"}], "San Francisco, California, United States")
        assert page.locator("#a").input_value() == "San Francisco, California, United States"
        assert time.monotonic() - started < 3
