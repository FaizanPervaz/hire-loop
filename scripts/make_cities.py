"""Make ``hireloop/cities.tsv`` from GeoNames ``cities15000.zip`` (CC BY 4.0). The download is not kept in the repo.

    python scripts/make_cities.py PATH/cities15000.zip

A name is in when the most peopled place carrying it has at least 150,000 people and no place carrying it in another
country has more than a tenth of that. "Carrying" is the name, the ascii name or any alternate name. An alternate
name stands for a city only with four letters or more: the list's alternates also hold airport codes. A name that is
a country, or a word a job page uses, is out.
"""

import io
import sys
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hireloop import cities, countries  # noqa: E402
from hireloop.text import normalise  # noqa: E402

FLOOR = 150_000
# Common English words that are also place names: on a job page they are words.
WORDS = frozenset("""remote hybrid office home global online anywhere worldwide field site mobile reading nice split
orange central bath most male mission enterprise university college academy centre center city town north south east
west upper lower new old port fort lake river beach park hill valley spring garden summit union liberty hope unity
victory progress industry commerce market sale bend canton deal surprise normal carmel paradise republic imperial
independence marina plaza downtown metro regional national international""".split())


def _plain(name: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return normalise(text, "")


def places(rows):
    """``(name, ascii name, alternates, country, population)`` for every line of the file."""
    for row in rows:
        parts = row.split("\t")
        if len(parts) > 14:
            yield parts[1], parts[2], [n for n in parts[3].split(",") if n], parts[8], int(parts[14] or 0)


def table(rows) -> dict:
    """``{name as compared: (country, city)}`` by the rule above."""
    every, carriers = list(places(rows)), {}
    for index, (name, plain, others, _, _) in enumerate(every):
        for said in {_plain(n) for n in (name, plain, *others)} - {""}:
            carriers.setdefault(said, []).append(index)
    found = {}
    for said, indexes in carriers.items():
        best = max(indexes, key=lambda i: every[i][4])
        name, plain, _, country, people = every[best]
        own = said in (_plain(name), _plain(plain))
        if people < FLOOR or (not own and (len(said) < 4 or not said.isascii())):
            continue
        if said in WORDS or countries.country(said):
            continue
        if any(every[i][3] != country and every[i][4] * 10 > people for i in indexes):
            continue
        found[said] = (country, plain or name)
    return found


def main(argv: list | None = None) -> int:
    [source] = argv if argv is not None else sys.argv[1:]
    with zipfile.ZipFile(source) as archive:
        with archive.open("cities15000.txt") as raw:
            found = table(io.TextIOWrapper(raw, encoding="utf-8").read().splitlines())
    head = [line for line in cities.TABLE.read_text(encoding="utf-8").splitlines() if line.startswith("#")][:2]
    lines = head + [f"{name}\t{code}\t{city}" for name, (code, city) in sorted(found.items())]
    cities.TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(found)} names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
