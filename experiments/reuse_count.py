"""E4 part A: how often a wording repeats at another company."""

import argparse

from experiments.common import ROOT, rows, write_result
from hireloop.text import normalise

# Listed apart: these make up most repeats.
_APART = {"linkedin": "profile_links", "github": "profile_links", "website": "profile_links",
          "other_links": "profile_links", "how_heard": "how_heard"}


def count(data: list[dict]) -> dict:
    """Occurrences and distinct wordings shared with another company, per group."""
    companies: dict[str, set] = {}
    items = []
    for row in data:
        key = normalise(row["label"], row["company"])
        companies.setdefault(key, set()).add(row["company"])
        group = _APART.get(row["record"]["meaning"], "rest")
        items.append({"company": row["company"], "key": key, "group": group})
    for item in items:
        item["shared"] = len(companies[item["key"]]) > 1
    totals = {}
    for group in ("all", "profile_links", "how_heard", "rest"):
        chosen = [i for i in items if group in ("all", i["group"])]
        distinct = {i["key"]: i["shared"] for i in chosen}
        totals[group] = {"occurrences": len(chosen), "occurrences_shared": sum(i["shared"] for i in chosen),
                         "distinct": len(distinct), "distinct_shared": sum(distinct.values())}
    return {"companies": len({i["company"] for i in items}), "totals": totals, "items": items}


def main(argv: list[str] | None = None) -> None:
    """Count one labelled file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    result = count(rows(args.file))
    print(f"companies: {result['companies']}")
    for group, totals in result["totals"].items():
        print(f"  {group:14} " + " ".join(f"{k}={v}" for k, v in totals.items()))
    print(write_result(args.out, "reuse_count", [args.file], result))


if __name__ == "__main__":
    main()
