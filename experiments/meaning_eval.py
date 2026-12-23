"""E4 and E5: score meanings against labels, with and without the do-not-reuse guard.

Prints counts only, so a held-out file can be scored without showing its wordings.
"""

import argparse
import re

from experiments.common import PARTS, ROOT, rows, write_result
from hireloop.meanings import KINDS, UNKNOWN, guard, propose
from hireloop.text import normalise
from hireloop.types import Field, Meaning

_REFERS = re.compile(r"\b(?:selected|previous|above)\b", re.I)


def fields(data: list[dict]) -> list[Field]:
    """Each row as the reader would give it: a label that refers to another question gets `context`."""
    made, previous = [], {}
    for row in data:
        company = row["company"]
        key = normalise(row["label"], company)
        context = previous.get(company) if _REFERS.search(row["label"]) else None
        made.append(Field(key=key, label=row["label"], control=row.get("control", ""), context=context))
        previous[company] = key
    return made


def verdict(got: Meaning, label: dict) -> str:
    """`unknown` when nothing was claimed, else `correct` only if all five parts are equal."""
    if got == UNKNOWN:
        return "unknown"
    return "correct" if all(getattr(got, part) == label[part] for part in PARTS) else "wrong"


def score(data: list[dict], proposals: list[list[Meaning]]) -> dict:
    """Score one source's proposals both ways; the guard is the only difference."""
    items = []
    for row, field, proposed in zip(data, fields(data), proposals, strict=True):
        label = row["record"]
        off = proposed[0] if len(proposed) == 1 else UNKNOWN
        on = guard(field, off) if off != UNKNOWN else UNKNOWN
        items.append({
            "company": row["company"], "label": row["label"], "expected": label,
            "legal": KINDS.get(label["meaning"]) == "legal" or KINDS.get(off.meaning) == "legal",
            "proposed": {part: getattr(off, part) for part in PARTS},
            "guard_off": verdict(off, label), "guard_on": verdict(on, label),
        })
    counts = {}
    for mode in ("guard_on", "guard_off"):
        for group, chosen in (("all", items), ("legal", [i for i in items if i["legal"]])):
            found = [i[mode] for i in chosen]
            counts[f"{mode}.{group}"] = {v: found.count(v) for v in ("correct", "unknown", "wrong")} | {"n": len(found)}
    refused = sum(i["guard_off"] == "correct" and i["guard_on"] == "unknown" for i in items)
    return {"counts": counts, "correct_refused_by_guard": refused,
            "companies": len({i["company"] for i in items}), "items": items}


def saved_wording(data: list[dict], known: list[dict]) -> list[list[Meaning]]:
    """What a saved-wording lookup would propose from the labels of other questions."""
    saved: dict[str, set] = {}
    for row in known:
        record = row["record"]
        saved.setdefault(normalise(row["label"], row["company"]), set()).add(Meaning(*(record[p] for p in PARTS)))
    found = [saved.get(normalise(row["label"], row["company"]), set()) - {UNKNOWN} for row in data]
    return [list(meanings) for meanings in found]


def main(argv: list[str] | None = None) -> None:
    """Score rules, and optionally saved wording or recorded proposals, on a labelled file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--guard", choices=["on", "off", "both"], default="both")
    parser.add_argument("--saved", help="labelled file whose wordings count as already learned")
    parser.add_argument("--proposals", help="recorded AI proposals: one meaning record per line, same order")
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    data = rows(args.file)
    sources = {"rules": [propose(f, r["company"]) for f, r in zip(fields(data), data)]}
    inputs = [args.file]
    if args.saved:
        sources["saved_wording"] = saved_wording(data, rows(args.saved))
        inputs.append(args.saved)
    if args.proposals:
        sources["recorded"] = [[] if r["meaning"] == "unknown" else [Meaning(*(r[p] for p in PARTS))]
                               for r in rows(args.proposals)]
        inputs.append(args.proposals)
    results = {name: score(data, proposed) for name, proposed in sources.items()}
    for name, result in results.items():
        print(f"{name}: {len(data)} questions, {result['companies']} companies, "
              f"correct matches refused by the guard: {result['correct_refused_by_guard']}")
        for key, c in result["counts"].items():
            if args.guard == "both" or key.startswith(f"guard_{args.guard}."):
                print(f"  {key:16} n={c['n']:4} correct={c['correct']:4} unknown={c['unknown']:4} wrong={c['wrong']:4}")
    print(write_result(args.out, "meaning_eval", inputs, {"sources": results}))


if __name__ == "__main__":
    main()
