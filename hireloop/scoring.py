"""Choose the fill method per site type and control from raw logs (bandit-style).

A method is proven when the Wilson lower bound of its recent success rate reaches
FLOOR. The cheapest proven method wins: fewest tokens, then least time, then name.
Nothing is explored here; alternatives are tried only in separate training runs.
"""

import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from hireloop.runlog import read_run

Z = 1.96  # 95%
FLOOR = 0.75  # 12 of 12 reaches it, 11 of 11 does not
WINDOW = 20  # recent attempts counted, so that a drop in success shows
AGENTS = frozenset({"learn", "experiment"})
LOCATORS = ("id", "name", "test_id", "label", "role", "css")
METHODS = {  # the methods controls.py has, by control
    "text": ("set_value",), "textarea": ("set_value",), "date": ("set_value",),
    "select": ("select_option",),
    "combobox": ("open_then_pick", "type_then_pick"),
    "multiselect": ("open_then_pick", "type_then_pick"),
    "typeahead": ("type_then_pick",),
    "radio": ("check",), "checkbox": ("check",), "checkbox_group": ("check",),
    "file": ("set_file",),
}


@dataclass(frozen=True)
class Decision:
    """What to do for one step of one site type. ``method`` None leaves the recipe as it is."""

    site_type: str
    step: str
    method: str | None
    action: str  # promote, demote, keep, repair or none
    reason: str


def wilson(successes: int, attempts: int, z: float = Z) -> float:
    """Lower end of the Wilson score interval; 0 with no attempts."""
    if not attempts:
        return 0.0
    share, square = successes / attempts, z * z
    centre = share + square / (2 * attempts)
    spread = z * math.sqrt(share * (1 - share) / attempts + square / (4 * attempts * attempts))
    return (centre - spread) / (1 + square / attempts)


def collect(runs_dir) -> dict:
    """``{(site_type, step): {method: [(ok, tokens, ms), ...]}}``, oldest first."""
    records: dict = {}
    for path in sorted(Path(runs_dir).glob("*.jsonl")):  # run ids start with the time
        lines, _ = read_run(path)
        start = next((x for x in lines if x.get("event") == "run_start"), {})
        site = (start.get("job") or {}).get("site_type")
        if start.get("agent") not in AGENTS or not site:
            continue
        for line in lines:
            detail = line.get("detail") or {}
            control, method = detail.get("control"), line.get("method")
            if line.get("event") != "step" or line.get("kind") != "fill" or method not in METHODS.get(control, ()):
                continue
            attempt = (line.get("ok") is True, detail.get("tokens") or 0, line.get("ms") or 0)
            records.setdefault((site, f"fill:{control}"), {}).setdefault(method, []).append(attempt)
            if detail.get("locator") in LOCATORS:
                step = records.setdefault((site, f"find:{control}"), {})
                step.setdefault(detail["locator"], []).append(attempt)
    return records


def _describe(method: str, attempts: list) -> str:
    successes = sum(a[0] for a in attempts)
    return (f"{method}: {successes}/{len(attempts)}, lower bound {wilson(successes, len(attempts)):.2f}, "
            f"{mean(a[1] for a in attempts):.0f} tokens, {mean(a[2] for a in attempts):.0f} ms")


def decide(records: dict, current: dict | None = None) -> list[Decision]:
    """One decision per step that has records. ``current`` maps (site_type, step) to the saved method."""
    current = current or {}
    decisions = []
    for key in sorted(records):
        recent = {method: attempts[-WINDOW:] for method, attempts in records[key].items()}
        proven = [m for m, a in recent.items() if wilson(sum(x[0] for x in a), len(a)) >= FLOOR]
        best = min(proven, key=lambda m: (mean(x[1] for x in recent[m]), mean(x[2] for x in recent[m]), m),
                   default=None)
        held = current.get(key)
        failing = held in recent and held not in proven and not all(x[0] for x in recent[held])
        if best is None:
            action = "repair" if failing else "keep" if held else "none"
            method = None if failing else held
        else:
            method = best
            action = "keep" if best == held else "demote" if failing else "promote"
        reason = "; ".join(_describe(m, recent[m]) for m in sorted(recent)) + f"; floor {FLOOR}"
        decisions.append(Decision(*key, method, action, reason))
    return decisions


def to_policy(decisions: list[Decision], site_type: str) -> dict:
    """The ``policy`` part of a site type's recipe (systemdesign 5)."""
    return {d.step: {"method": d.method, "reason": d.reason}
            for d in decisions if d.site_type == site_type and d.method}
