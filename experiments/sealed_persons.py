"""After the sealed test, NOT part of it: the SAME replies answered for persons in other situations. No AI call.

    python -m experiments.sealed_persons ITEMS --profile PROFILE

The test person may work and needs no sponsorship, so two different questions often have the same answer for them, and a
wrong reading does not show. Truth here is what the label's own meaning gives for the person, by the same program.
Prints totals only.
"""

import argparse
import copy
import json
import tempfile
from collections import Counter
from pathlib import Path

from experiments.common import PARTS
from experiments.sealed_readings import answered, as_field, judge, reader
from hireloop import meanings
from hireloop import profile as profiles
from hireloop.meanings import KINDS, UNKNOWN
from hireloop.types import Meaning

STATUS = {  # authorized, needs sponsorship now, needs it later
    "the test person: allowed, no help needed": (True, False, False),
    "not allowed, needs help now and later": (False, True, True),
    "allowed today, will need help later": (True, False, True),
    "allowed only with an employer's help": (True, True, True),
}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("items", type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    args = parser.parse_args(argv)
    items, base = (json.loads(p.read_text(encoding="utf-8")) for p in (args.items, args.profile))
    for name, (allowed, now, later) in STATUS.items():
        data = copy.deepcopy(base)
        data["work_status"]["US"] |= {"authorized": allowed, "needs_sponsorship_now": now, "needs_sponsorship_future": later}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            run = reader(profiles.load(path), None)
        totals = {"AI alone": Counter(), "with the guard": Counter()}
        wrong = Counter()
        for item in items:
            field = as_field(item["row"])
            truth = answered(run, Meaning(*(item["row"]["record"][p] for p in PARTS)), field)
            truth = truth if truth in ("yes", "no") else "stop"
            said = Meaning(*(item["said"][p] for p in PARTS))
            kept = meanings.guard(field, said) if said != UNKNOWN else UNKNOWN
            for way, reading in (("AI alone", said), ("with the guard", kept)):
                got = judge(answered(run, reading, field), truth)
                totals[way][got] += 1
                if got == "WRONG":
                    rule = meanings.propose(field, "")
                    wrong[way, "legal" if KINDS.get(said.meaning) == "legal" else "other",
                          "a rule reads it" if len(rule) == 1 and meanings.guard(field, rule[0]) != UNKNOWN else "no rule"] += 1
        print(f"\n{name}")
        for way, c in totals.items():
            print(f"  {way:15} right {c['right']:3}  WRONG {c['WRONG']:3}  none {c['none']:3}")
        print("  where wrong:", {" / ".join(k): v for k, v in sorted(wrong.items())} or "-")


if __name__ == "__main__":
    main()
