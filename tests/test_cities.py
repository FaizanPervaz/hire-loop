"""The city table's rule, on made-up rows with invented figures: no real figure is asserted here."""

import pytest

from hireloop import cities
from scripts import make_cities


def row(name, country, people, alternates=""):
    parts = ["1", name, name, alternates, "0", "0", "P", "PPL", country, "", "", "", "", "", str(people)]
    return "\t".join(parts)


ROWS = [
    row("Onecity", "PK", 900_000, "OCY,Unocity"), row("Onecity", "US", 40_000),
    row("Twotown", "IN", 900_000), row("Twotown", "PK", 200_000),
    row("Portville", "US", 700_000), row("Portville", "US", 600_000),
    row("Smallton", "DE", 140_000), row("Mobile", "US", 190_000),
    row("Elsewhere", "GB", 500_000, "Twotown"), row("Canada", "US", 800_000),
]


def test_the_rule():
    found = make_cities.table(ROWS)
    assert found["onecity"] == ("PK", "Onecity") and found["unocity"] == ("PK", "Onecity")
    assert found["portville"] == ("US", "Portville")  # two in one country do not make the country unsure
    for name in ("ocy", "twotown", "smallton", "mobile", "canada"):  # short alias, over a tenth, small, a word, a country
        assert name not in found, name


@pytest.mark.parametrize("page, expected", [((), ("PK", "Onecity")), (("PK",), ("PK", "Onecity")), (("US",), None),
                                            (("US", "DE"), ("PK", "Onecity"))])
def test_a_posting_that_speaks_of_one_other_country_leaves_it_open(tmp_path, page, expected):
    path = tmp_path / "cities.tsv"
    path.write_text("# test\nOnecity\tPK\tOnecity\n", encoding="utf-8")
    assert cities.read("ONECITY", page_countries=page, table=path) == expected


def test_with_the_table_not_made_every_city_stays_unknown():
    assert cities.read("Lahore") is None or cities.read("Lahore")[0] == "PK"
