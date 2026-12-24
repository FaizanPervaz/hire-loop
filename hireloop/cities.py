"""Which country a city's name stands for, for a posting that names only the city (systemdesign §4).

The table ``cities.tsv`` is made from GeoNames by ``scripts/make_cities.py``; a name is in it only when it means one
country in practice. No entry is written from memory. Anything not in it stays unknown.
"""

from functools import lru_cache
from pathlib import Path

from hireloop.text import normalise

TABLE = Path(__file__).with_name("cities.tsv")


@lru_cache(maxsize=None)
def _table(path: str) -> dict:
    """``{name as compared: (country code, the city's own name)}``; lines starting with # say where it is from."""
    found = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, code, city = line.split("\t")[:3]
            found[normalise(name, "")] = (code, city)
    return found


def read(name: str, *, page_countries=(), table: Path = TABLE) -> tuple[str, str] | None:
    """``(country code, the words to show)`` for a bare city name, else None.

    ``page_countries``: the countries the posting's text names. Exactly one that is not the city's leaves it open: a
    small place of that name may be meant.
    """
    found = _table(str(table)).get(normalise(name, ""))
    if found is None:
        return None
    code, city = found
    if len(set(page_countries)) == 1 and code not in set(page_countries):
        return None
    return code, city
