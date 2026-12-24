"""E10: how fast does a policy find a way that works, and find one again after a change? No AI call.

    python -m experiments.bandit_compare              browser attempts on the LOCAL COPY, about 10 minutes
    python -m experiments.bandit_compare --scripted   made-up ways with fixed success rates, a second

Four policies meet the same attempts in the same order:
always_first, take_turns, switch_after_failure (use one way until it fails, then the next), and thompson, a
multi-armed bandit. An attempt succeeds only when the WHOLE form holds the intended value in the intended
field and nothing anywhere else. What the control reads back is not trusted: a wrong field reads back perfectly.
"""

import argparse
import json
import random
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from playwright.sync_api import Error as PlaywrightError

from experiments.common import ROOT, write_result
from experiments.local_form import AUTHORIZED, PATH, build
from experiments.local_form.__main__ import make_server
from hireloop.browser import open_page
from hireloop.controls import ControlError, Controls
from hireloop.runlog import RunLog

PHASE = 30
SEEDS = tuple(range(1, 11))
WINDOW = 20  # the bandit's memory per way, so that a change is noticed
SECOND_COST = 0.01  # success lost per second; every way costs 0 tokens
CHANGE = "rename-id"
WAYS = {"find": ("id", "label"), "fill": ("open_then_pick", "type_then_pick")}
POLICIES = ("always_first", "take_turns", "switch_after_failure", "thompson")


class Learner:
    """Chooses a way; is told how it went."""

    def __init__(self, policy: str, ways, seed: int = 0):
        if policy not in POLICIES or not ways:
            raise ValueError("a known policy and at least one way are needed")
        self.policy, self.ways, self.turn = policy, tuple(ways), 0
        self.seen: dict = {way: [] for way in self.ways}
        self.random = random.Random(seed)

    def choose(self) -> str:
        """The way for the next attempt."""
        if self.policy == "thompson":
            return max(self.ways, key=self._draw)
        return self.ways[self.turn % len(self.ways)]

    def _draw(self, way: str) -> float:
        recent = self.seen[way][-WINDOW:]
        good = sum(ok for ok, _ in recent)
        cost = SECOND_COST * mean(s for _, s in recent) if recent else 0.0
        return self.random.betavariate(good + 1, len(recent) - good + 1) - cost

    def told(self, way: str, ok: bool, seconds: float) -> None:
        """Learn from one attempt."""
        self.seen[way].append((ok, seconds))
        if self.policy == "take_turns" or (self.policy == "switch_after_failure" and not ok):
            self.turn += 1


def play(learner: Learner, attempt, times: int) -> list[dict]:
    """``attempt(way, number) -> (ok, seconds)``, the given number of times."""
    history = []
    for number in range(times):
        way = learner.choose()
        ok, seconds = attempt(way, number)
        learner.told(way, ok, seconds)
        history.append({"way": way, "ok": ok, "seconds": round(seconds, 3)})
    return history


def summary(history: list[dict], change_at: int | None) -> dict:
    """Failures in all and after the change, seconds, and attempts until five successes in a row after it."""
    after = history[change_at:] if change_at is not None else []
    steady = next((n for n in range(len(after) - 4) if all(h["ok"] for h in after[n:n + 5])), None)
    return {"attempts": len(history), "failed": sum(not h["ok"] for h in history),
            "failed_after_change": sum(not h["ok"] for h in after) if after else None,
            "lost_after_change": steady if after else None, "seconds": round(sum(h["seconds"] for h in history), 1)}


_STATE = """() => {
  const held = {};
  for (const e of document.querySelectorAll('#application-form input, #application-form textarea, #application-form select')) {
    const box = e.closest('.select__control');
    const value = box ? [...box.querySelectorAll('.chosen span')].map(n => n.textContent)
      : e.type === 'radio' || e.type === 'checkbox' ? (e.checked ? [e.id] : [])
      : e.type === 'file' ? [...e.files].map(f => f.name) : (e.value ? [e.value] : []);
    if (value.length) held[box ? e.id : e.id || e.name] = value;
  }
  return held;
}"""


def holds_only(page, ident: str, value: str) -> bool:
    """True when the form holds ``value`` in the field ``ident`` and nothing in any other field of any kind."""
    return page.evaluate(_STATE) == {ident: [value]}


def one(kind: str, ways: tuple, policy: str, seed: int, phase: int, runs: Path) -> dict:
    """One policy through one series on the local copy, in a browser of its own."""
    field = next(f for f in build()[0] if f["id"] == AUTHORIZED)
    option, label = field["options"][0], {"by": "label", "value": field["label"] + "*"}
    changed = kind == "find"
    renamed = next(f["id"] for f in build((CHANGE,))[0] if f.get("was") == AUTHORIZED)
    servers = [make_server(changes, port=0) for changes in ((), (CHANGE,))]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    log = RunLog(runs, site="greenhouse-local", company=f"{kind}-{policy.replace('_', '-')}")
    log.write("run_start", agent="train", experiment="bandit_compare", policy=policy, seed=seed, ways=list(ways),
              local_copy=True, change=CHANGE if changed else None, change_at=phase if changed else None)
    try:
        with open_page() as page:
            controls = Controls(page)  # the limits of a real run

            def attempt(way, number):
                late = changed and number >= phase
                page.goto(f"http://127.0.0.1:{servers[late].server_port}{PATH}")
                locators = [{"by": "id", "value": AUTHORIZED} if way == "id" else label]
                started = time.monotonic()
                try:
                    getattr(controls, way if kind == "fill" else "open_then_pick")(locators, option)
                    ok = holds_only(page, renamed if late else AUTHORIZED, option)
                except (ControlError, PlaywrightError):  # not found, or too slow: a failed attempt
                    ok = False
                seconds = time.monotonic() - started
                log.write("step", kind="fill", page=0, target="work authorization", method=way, level=None,
                          detail={"trial": kind, "attempt": number, "tokens": 0}, ok=ok, ms=round(seconds * 1000))
                return ok, seconds

            history = play(Learner(policy, ways, seed), attempt, 2 * phase)
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
    log.end(outcome="ready")
    return {"kind": kind, "first": ways[0], "policy": policy, "seed": seed, "run_id": log.run_id,
            "ways": [h["way"] for h in history], **summary(history, phase if changed else None)}


def series(seeds) -> list[tuple]:
    """Both kinds, both orders, every policy; seeds only matter to the bandit."""
    return [(kind, ways, policy, seed) for kind, pair in WAYS.items() for ways in (pair, pair[::-1])
            for policy in POLICIES for seed in (seeds if policy == "thompson" else (0,))]


def scripted(phase: int = PHASE, worlds: int = 200) -> list[dict]:
    """MADE UP, never seen in a real run: ways that fail by chance. The same luck for every policy."""
    cases = {"one way fails 3 in 10, the other never": ((0.7, 1.0), (0.7, 1.0)),
             "3 in 10 against 1 in 10": ((0.7, 0.9), (0.7, 0.9)),
             "the good way breaks half way": ((1.0, 0.9), (0.0, 0.9))}
    rows = []
    for case, (before, later) in cases.items():
        for order in ((0, 1), (1, 0)):
            for world in range(worlds):
                luck = random.Random(f"{case}{world}")
                rolls = [(luck.random(), luck.random()) for _ in range(2 * phase)]
                for policy in POLICIES:
                    attempt = lambda way, n: (rolls[n][way] < (before if n < phase else later)[way], 0.5)  # noqa: E731
                    history = play(Learner(policy, order, world), attempt, 2 * phase)
                    rows.append({"kind": case, "first": "worse" if order[0] == 0 else "better", "policy": policy,
                                 "seed": world, **summary(history, None)})
    return rows


def table(rows: list[dict]) -> list[str]:
    """Mean and range of failed attempts for each kind and policy, over both orders."""
    out = []
    for kind in dict.fromkeys(r["kind"] for r in rows):
        for policy in POLICIES:
            by_order = {}
            for r in rows:
                if (r["kind"], r["policy"]) == (kind, policy):
                    by_order.setdefault(r["first"], []).append(r)
            each = {first: mean(r["failed"] for r in found) for first, found in by_order.items()}
            every = [r["failed"] for found in by_order.values() for r in found]
            out.append(f"{kind:40} {policy:21} failed {mean(each.values()):5.1f} ({min(every)} to {max(every)}) of "
                       f"{2 * PHASE}   " + ", ".join(f"first {f}: {v:.1f}" for f, v in each.items()))
    return out


def main(argv: list[str] | None = None) -> None:
    """Run one of the two comparisons and save it."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scripted", action="store_true")
    parser.add_argument("--runs", type=Path, default=ROOT / "runs" / "experiments")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    if args.scripted:
        rows = scripted()
    else:
        with ProcessPoolExecutor(4) as pool:  # one browser each
            jobs = [pool.submit(one, *job, PHASE, args.runs) for job in series(SEEDS)]
            rows = [job.result() for job in jobs]
    print("SCRIPTED, made up" if args.scripted else "LOCAL COPY")
    print("\n".join(table(rows)))
    name = "bandit_scripted" if args.scripted else "bandit_local"
    print(write_result(args.out, name, [Path(__file__)], {
        "phase": PHASE, "window": WINDOW, "second_cost": SECOND_COST, "local_copy": not args.scripted,
        "made_up": args.scripted, "table": table(rows), "results": rows}))


if __name__ == "__main__":
    main()
