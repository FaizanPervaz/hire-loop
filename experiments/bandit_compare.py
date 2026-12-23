"""E10: the bandit against always-first and round-robin, on the LOCAL COPY only.

``python -m experiments.bandit_compare`` finds and fills one dropdown PHASE times on
the unchanged copy, then PHASE times after ``rename-id`` breaks the id locator. Every
attempt is logged; one result file is written to ``evidence/experiments/``.
"""

import json
import sys
import threading
import time
from pathlib import Path

from experiments.local_form import AUTHORIZED, PATH, build
from experiments.local_form.__main__ import make_server
from hireloop.bandit import SECOND_COST, TOKEN_COST, WINDOW, AlwaysFirst, RoundRobin, Thompson, train
from hireloop.browser import open_page
from hireloop.controls import ControlError, Controls
from hireloop.runlog import RunLog

PHASE = 30
SEEDS = (1, 2, 3, 4, 5)
ARMS = ("id", "name", "label")
CHANGE = "rename-id"
SITE = "greenhouse-local"


def _summary(history: list[dict], phase: int) -> dict:
    """Failures, tokens and how many attempts until the working arm is kept, per phase."""
    out = {}
    for name, part in (("unchanged", history[:phase]), ("changed", history[phase:])):
        misses = [n for n, h in enumerate(part) if not h["ok"]]
        # "found": the first attempt from which five in a row succeed.
        found = next((n + 1 for n in range(len(part) - 4) if all(h["ok"] for h in part[n:n + 5])), None)
        out[name] = {"attempts": len(part), "failed": len(misses), "tokens": sum(h["tokens"] for h in part),
                     "found_at_attempt": found, "seconds": round(sum(h["seconds"] for h in part), 2)}
    return out


def run(runs_dir="runs", out_dir="evidence/experiments", phase=PHASE, seeds=SEEDS) -> Path:
    """Run every learner over the same two phases and return the result file."""
    field = next(f for f in build()[0] if f["id"] == AUTHORIZED)
    option = field["options"][0]
    by_arm = {"id": AUTHORIZED, "name": AUTHORIZED, "label": field["label"] + "*"}
    learners = [("always_first", lambda: AlwaysFirst(ARMS), None), ("round_robin", lambda: RoundRobin(ARMS), None)]
    learners += [("thompson", lambda seed=seed: Thompson(ARMS, seed), seed) for seed in seeds]
    servers = [make_server(changes, port=0) for changes in ((), (CHANGE,))]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    results, run_ids = [], []
    try:
        with open_page() as page:
            controls = Controls(page, timeout_ms=1500)
            for name, make, seed in learners:
                log = RunLog(runs_dir, site=SITE, company=f"bandit-{name}")
                log.write("run_start", agent="experiment", experiment="bandit_compare", learner=name, seed=seed,
                          job={"site_type": SITE}, local_copy=True, change=CHANGE, change_at=phase)

                def attempt(arm, number):
                    server = servers[number >= phase]
                    page.goto(f"http://127.0.0.1:{server.server_port}{PATH}")
                    started, actual = time.monotonic(), None
                    try:
                        locators = [{"by": arm, "value": by_arm[arm]}]
                        controls.open_then_pick(locators, option)
                        actual = controls.read("combobox", locators)
                        ok = actual == option
                    except ControlError:
                        ok = False
                    seconds = time.monotonic() - started
                    log.write("step", kind="fill", page=0, target="work authorization", method="open_then_pick",
                              level=None, detail={"control": "combobox", "locator": arm, "expected": option,
                                                  "actual": actual, "attempt": number, "tokens": 0},
                              ok=ok, ms=round(seconds * 1000))
                    return ok, 0, seconds

                history = train(make(), attempt, 2 * phase)
                log.end(outcome="ready")
                run_ids.append(log.run_id)
                results.append({"learner": name, "seed": seed, "run_id": log.run_id,
                                "arms": [h["arm"] for h in history], **_summary(history, phase)})
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"bandit-{run_ids[0]}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump({"experiment": "bandit_compare", "local_copy": True, "arms": ARMS, "phase": phase,
                   "change": CHANGE, "token_cost": TOKEN_COST, "second_cost": SECOND_COST, "window": WINDOW,
                   "results": results}, file, indent=1)
        file.write("\n")
    return path


def main() -> int:
    result = json.loads(run().read_text(encoding="utf-8"))
    print("learner       seed  unchanged: failed, found at | changed: failed, found at   (LOCAL COPY)")
    for r in result["results"]:
        a, b = r["unchanged"], r["changed"]
        print(f"{r['learner']:13} {r['seed'] or '-'!s:4}  {a['failed']:3}, {a['found_at_attempt']!s:5}"
              f"            | {b['failed']:3}, {b['found_at_attempt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
