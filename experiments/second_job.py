"""How much of a second job's form was already seen at the same company? Counting only, no AI, no browser.

    python -m experiments.second_job

Shows: of the required questions of a second, different job, how many had the same wording in the first job's
form. Needs: experiments/data/second_jobs.json, the public Greenhouse question lists of two jobs at each of the
companies the agent was built on, saved once. Loads nothing from outside. Standard fields (name, email, phone,
CV) are left out: they are the same everywhere and would make the share look better.
"""

import argparse
import json

from experiments.common import ROOT, write_result
from hireloop.text import normalise

DATA = ROOT / "experiments" / "data" / "second_jobs.json"


def count(companies: list[dict]) -> list[dict]:
    """For each company: required questions of the second job, how many are known, and the new wordings."""
    found = []
    for row in companies:
        name = row["company_name"]
        seen = {normalise(q["label"], name) for q in row["first"]["questions"]}
        asked = [q["label"] for q in row["second"]["questions"] if q["required"]]
        new = [label for label in asked if normalise(label, name) not in seen]
        found.append({"company": row["company"], "required": len(asked), "same": len(asked) - len(new), "new": new})
    return found


def main(argv: list[str] | None = None) -> None:
    """Count, print and save."""
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    per_company = count(json.loads(DATA.read_text(encoding="utf-8")))
    required, same = (sum(row[key] for row in per_company) for key in ("required", "same"))
    nothing_new = sum(not row["new"] for row in per_company)
    for row in per_company:
        print(f"{row['company']:12} {row['same']:2} of {row['required']:2}", "; ".join(q[:50] for q in row["new"][:3]))
    print(f"same wording: {same} of {required} ({same / required:.0%}); nothing new at {nothing_new} of {len(per_company)}")
    print(write_result(ROOT / "evidence" / "experiments", "second_job", [DATA], {
        "companies": len(per_company), "required": required, "same": same, "nothing_new": nothing_new,
        "per_company": per_company}))


if __name__ == "__main__":
    main()
