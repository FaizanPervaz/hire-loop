"""The applicant's own city among a list's suggestions: that one, or none."""

import pytest

from hireloop.places import same_place

MINE = "San Francisco, California, United States"
LEVER = ["San Francisco, CA, USA", "San Francisco, Agusan Del Sur, Caraga, PHL", "San Francisco, San Justo, Córdoba, ARG",
         "San Francisco, Petén, GTM", "San Francisco, Maracaibo, San Francisco, Zulia, VEN"]


def test_exactly_the_right_one_of_the_suggestions_seen_on_a_real_form():
    assert [p for p in LEVER if same_place(p, MINE)] == ["San Francisco, CA, USA"]


@pytest.mark.parametrize("offered", [
    "South San Francisco, CA, USA", "San Francisco, CO, USA", "San Francisco, CA, BRA", "San Francisco, USA",
    "San Francisco, California, Mexico", "San Jose, CA, USA", "San Francisco Bay Area", "", "San Francisco",
])
def test_anything_else_is_another_place(offered):
    assert not same_place(offered, MINE)


@pytest.mark.parametrize("offered,wanted", [
    ("Berlin, Germany", "Berlin, Germany"), ("Austin, TX, US", "Austin, Texas, United States"),
    ("New York, NY, United States of America", "New York, New York, USA"),
])
def test_the_usual_spellings(offered, wanted):
    assert same_place(offered, wanted)


def test_the_queries_narrow_from_the_city_to_the_region():
    from hireloop.places import queries

    assert queries("San Francisco, California, United States") == [
        "San Francisco", "San Francisco, CA", "San Francisco, California, United States"]
    assert queries("San Francisco, CA, USA") == ["San Francisco", "San Francisco, CA", "San Francisco, CA, USA"]
    assert queries("Berlin, Germany") == ["Berlin", "Berlin, Germany"]
    assert queries("Remote") == ["Remote"]


def test_what_was_picked_in_the_first_round_is_carried_to_the_next():
    from hireloop.app.view import picked

    lines = [{"event": "step", "kind": "fill", "ok": True, "method": "type_then_pick", "target": "current location",
              "detail": {"actual": "San Francisco, CA, USA"}},
             {"event": "step", "kind": "fill", "ok": False, "method": "type_then_pick", "target": "school",
              "detail": {"actual": ""}},
             {"event": "step", "kind": "fill", "ok": True, "method": "set_value", "target": "name",
              "detail": {"actual": "Jordan"}}]
    assert picked(lines) == {"current location": "San Francisco, CA, USA"}
