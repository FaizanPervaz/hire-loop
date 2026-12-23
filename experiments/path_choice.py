"""E10: method scores from all raw logs. ``python -m experiments.path_choice runs/``

Prints each decision with its reason and writes the same into a new run log. It does
not change the cache.
"""

import argparse
import sys

from hireloop.runlog import RunLog
from hireloop.scoring import collect, decide


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="experiments.path_choice")
    parser.add_argument("runs", metavar="DIR")
    args = parser.parse_args(argv)
    decisions = decide(collect(args.runs))
    if not decisions:
        print("no fill steps with a control and a method in these logs: no choice to make")
        return 0
    log = RunLog(args.runs, site="experiment", company="path-choice")
    log.write("run_start", agent="experiment", experiment="path_choice")
    for d in decisions:
        log.write("step", kind="choose", page=None, target=f"{d.site_type} {d.step}", method=d.method,
                  level="site_type", detail={"action": d.action, "reason": d.reason}, ok=True, ms=0)
        print(f"{d.site_type} {d.step}: {d.action} {d.method or '-'} ({d.reason})")
    log.end(outcome="ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
