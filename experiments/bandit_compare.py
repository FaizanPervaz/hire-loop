"""E10: the bandit against always-first and round-robin, on the LOCAL COPY only.

``python -m experiments.bandit_compare`` runs two comparisons, each in both arm
orders, with ten seeds for the bandit:

* find: locate one dropdown by id or label. PHASE attempts on the unchanged copy,
  then PHASE after ``rename-id`` breaks the id.
* fill: open-then-pick or type-then-pick, 2 x PHASE attempts, no site change.

An attempt succeeds only when the intended field, and no other, holds the intended
value in the page's own state. Readback is not trusted: a wrong locator reads back
perfectly. Every attempt is logged; one result file goes to evidence/experiments/.
"""

import json
import sys
import threading
import time
from pathlib import Path
from statistics import mean

from experiments.local_form import AUTHORIZED, PATH, build
from experiments.local_form.__main__ import make_server
from hireloop.bandit import SECOND_COST, TOKEN_COST, WINDOW, AlwaysFirst, RoundRobin, Thompson, train
from hireloop.browser import open_page
from hireloop.controls import ControlError, Controls
from hireloop.runlog import RunLog
from hireloop.scoring import FLOOR, wilson

PHASE = 30
SEEDS = tuple(range(1, 11))
CHANGE = "rename-id"
SITE = "greenhouse-local"
ARMS = {"find": ("id", "label"), "fill": ("open_then_pick", "type_then_pick")}

_STATE = """() => Object.fromEntries([...document.querySelectorAll('[data-field]')].map(box => [
    box.dataset.field,
    [...box.closest('.select__control').querySelectorAll('.chosen span')].map(n => n.textContent)])
  .filter(([, values]) => values.length))"""


def holds_only(page, field: str, value: str) -> bool:
    """True when the form's own state has ``value`` in ``field`` and nothing in any other dropdown."""
    return page.evaluate(_STATE) == {field: [value]}


def _gate(history: list[dict]) -> int | None:
    """Attempts until some arm's last attempts pass the promotion gate."""
    seen: dict = {}
    for number, h in enumerate(history, 1):
        attempts = seen.setdefault(h["arm"], [])
        attempts.append(h["ok"])
        recent = attempts[-WINDOW:]
        if wilson(sum(recent), len(recent)) >= FLOOR:
            return number
    return None


def _summary(history: list[dict], phase: int, changed: bool) -> dict:
    after = history[phase:]
    recovered = next((n + 1 for n in range(len(after) - 4) if all(h["ok"] for h in after[n:n + 5])), None)
    return {
        "attempts": len(history),
        "failed": sum(not h["ok"] for h in history),
        "tokens": sum(h["tokens"] for h in history),
        "ms": round(1000 * sum(h["seconds"] for h in history)),
        "passed_gate_at": _gate(history),
        "recovered_after_change": recovered if changed else None,
    }


def run(runs_dir="runs", out_dir="evidence/experiments", phase=PHASE, seeds=SEEDS, kinds=("find", "fill")) -> Path:
    """Run every policy over the same attempts and return the result file."""
    field = next(f for f in build()[0] if f["id"] == AUTHORIZED)
    option, label = field["options"][0], {"by": "label", "value": field["label"] + "*"}
    servers = [make_server(changes, port=0) for changes in ((), (CHANGE,))]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    results = []
    try:
        with open_page() as page:
            controls = Controls(page, timeout_ms=1500)

            def compare(kind, arms, policy, seed):
                learner = {"always_first": lambda: AlwaysFirst(arms), "round_robin": lambda: RoundRobin(arms),
                           "thompson": lambda: Thompson(arms, seed)}[policy]()
                changed = kind == "find"
                log = RunLog(runs_dir, site=SITE, company=f"{kind}-{policy}")
                log.write("run_start", agent="train", experiment="bandit_compare", learner=policy, seed=seed,
                          arms=list(arms), job={"site_type": SITE}, local_copy=True,
                          change=CHANGE if changed else None, change_at=phase if changed else None)

                def attempt(arm, number):
                    server = servers[changed and number >= phase]
                    page.goto(f"http://127.0.0.1:{server.server_port}{PATH}")
                    method = arm if kind == "fill" else "open_then_pick"
                    by = arm if kind == "find" else "label"
                    locators = [{"by": "id", "value": AUTHORIZED} if by == "id" else label]
                    started = time.monotonic()
                    try:
                        getattr(controls, method)(locators, option)
                        ok = holds_only(page, AUTHORIZED, option)
                    except ControlError:
                        ok = False
                    seconds = time.monotonic() - started
                    log.write("step", kind="fill", page=0, target="work authorization", method=method, level=None,
                              detail={"control": "combobox", "locator": by, "learner": kind, "expected": option,
                                      "attempt": number, "tokens": 0}, ok=ok, ms=round(seconds * 1000))
                    return ok, 0, seconds

                history = train(learner, attempt, 2 * phase)
                log.end(outcome="ready")
                results.append({"kind": kind, "arms": list(arms), "policy": policy, "seed": seed,
                                "run_id": log.run_id, "chosen": [h["arm"] for h in history],
                                **_summary(history, phase, changed)})

            for kind in kinds:
                for arms in (ARMS[kind], ARMS[kind][::-1]):
                    compare(kind, arms, "always_first", None)
                    compare(kind, arms, "round_robin", None)
                    for seed in seeds:
                        compare(kind, arms, "thompson", seed)
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"bandit-{results[0]['run_id']}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump({"experiment": "bandit_compare", "local_copy": True, "phase": phase, "change": CHANGE,
                   "token_cost": TOKEN_COST, "second_cost": SECOND_COST, "window": WINDOW, "floor": FLOOR,
                   "results": results}, file, indent=1)
        file.write("\n")
    return path


def _spread(rows: list[dict], name: str) -> str:
    values = [r[name] for r in rows if r[name] is not None]
    if not values:
        return "never"
    missed = f", never in {len(rows) - len(values)}" if len(values) < len(rows) else ""
    return f"{mean(values):.1f} ({min(values)}-{max(values)}{missed})"


def table(results: list[dict]) -> str:
    """Mean and range per comparison, arm order and policy."""
    out = ["LOCAL COPY. mean (range) over runs"]
    groups = dict.fromkeys((r["kind"], tuple(r["arms"]), r["policy"]) for r in results)
    for kind, arms, policy in groups:
        rows = [r for r in results if (r["kind"], tuple(r["arms"]), r["policy"]) == (kind, arms, policy)]
        out.append(
            f"{kind} first={arms[0]} {policy}: failed {_spread(rows, 'failed')}, tokens {_spread(rows, 'tokens')}, "
            f"ms {_spread(rows, 'ms')}, gate at {_spread(rows, 'passed_gate_at')}, "
            f"recovered {_spread(rows, 'recovered_after_change') if kind == 'find' else 'no change'}")
    return "\n".join(out)


def main() -> int:
    path = run()
    print(table(json.loads(path.read_text(encoding="utf-8"))["results"]))
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
