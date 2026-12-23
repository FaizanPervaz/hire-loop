"""Choose the method per site type and control from raw logs (systemdesign 11).

Training runs on the local form copy promote a method; only real runs demote one.
The two records are never mixed. A method is proven when the Wilson lower bound of
its recent training success reaches FLOOR. The cheapest proven method wins: fewest
tokens, then least time, then name.
"""

import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from hireloop.runlog import read_run

Z = 1.96  # 95%
FLOOR = 0.75  # 12 of 12 reaches it, 11 of 11 does not
WINDOW = 20  # recent training attempts counted
REAL_WINDOW, REAL_FAILURES = 10, 2  # this many real failures in the last ten demote
CHEAPER = 0.8  # a challenger must be at least 20% cheaper than a proven method
SOURCES = {"train": "train", "learn": "real"}  # agent in the log -> record
LOCAL = "-local"  # greenhouse-local trains for greenhouse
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
    """``{(site_type, step): {method: {"train": [...], "real": [...]}}}``, oldest first.

    Each attempt is ``(ok, tokens, ms)``. In a training run ``detail.learner`` says
    whether the find or the fill arm was on trial; the other is not charged.
    """
    records: dict = {}
    for path in sorted(Path(runs_dir).glob("*.jsonl")):  # run ids start with the time
        lines, _ = read_run(path)
        start = next((x for x in lines if x.get("event") == "run_start"), {})
        site = (start.get("job") or {}).get("site_type")
        source = SOURCES.get(start.get("agent"))
        if not source or not site:
            continue
        if source == "train":
            site = site.removesuffix(LOCAL)
        for line in lines:
            detail = line.get("detail") or {}
            control, method = detail.get("control"), line.get("method")
            if line.get("event") != "step" or line.get("kind") != "fill" or method not in METHODS.get(control, ()):
                continue
            attempt = (line.get("ok") is True, detail.get("tokens") or 0, line.get("ms") or 0)
            trial = detail.get("learner") if source == "train" else None
            arms = []
            if trial != "find":
                arms.append((f"fill:{control}", method))
            if trial != "fill" and detail.get("locator") in LOCATORS:
                arms.append((f"find:{control}", detail["locator"]))
            for step, arm in arms:
                record = records.setdefault((site, step), {}).setdefault(arm, {"train": [], "real": []})
                record[source].append(attempt)
    return records


def _rate(attempts: list) -> str:
    successes = sum(a[0] for a in attempts)
    return f"{successes}/{len(attempts)}"


def _describe(method: str, record: dict) -> str:
    train, real = record["train"][-WINDOW:], record["real"][-REAL_WINDOW:]
    text = f"{method}: "
    if train:
        text += (f"training {_rate(train)}, lower bound {wilson(sum(a[0] for a in train), len(train)):.2f}, "
                 f"{mean(a[1] for a in train):.0f} tokens, {mean(a[2] for a in train):.0f} ms")
    else:
        text += "no training record"
    return text + (f", real {_rate(real)}" if real else "")


def _demoted(record: dict) -> bool:
    return sum(not a[0] for a in record["real"][-REAL_WINDOW:]) >= REAL_FAILURES


def _proven(record: dict) -> bool:
    train = record["train"][-WINDOW:]
    return wilson(sum(a[0] for a in train), len(train)) >= FLOOR and not _demoted(record)


def _cost(record: dict) -> tuple[float, float]:
    train = record["train"][-WINDOW:]
    return mean(a[1] for a in train), mean(a[2] for a in train)


def _much_cheaper(new: tuple, old: tuple) -> bool:
    """At least 20% cheaper: in tokens, or in time when the tokens are equal."""
    if new[0] != old[0]:
        return new[0] <= old[0] * CHEAPER
    return new[1] <= old[1] * CHEAPER


def decide(records: dict, current: dict | None = None) -> list[Decision]:
    """One decision per step that has records. ``current`` maps (site_type, step) to the saved method."""
    current = current or {}
    decisions = []
    for key in sorted(records):
        arms = records[key]
        best = min((m for m in arms if _proven(arms[m])), key=lambda m: (*_cost(arms[m]), m), default=None)
        held = current.get(key)
        if held in arms and _demoted(arms[held]):
            method, action = best, "demote" if best else "repair"
        elif best is None:
            method, action = held, "keep" if held else "none"
        elif held is None:
            method, action = best, "promote"
        elif held == best or (held in arms and _proven(arms[held])
                              and not _much_cheaper(_cost(arms[best]), _cost(arms[held]))):
            method, action = held, "keep"
        else:
            method, action = best, "promote"
        reason = "; ".join(_describe(m, arms[m]) for m in sorted(arms))
        reason += f"; training on the local copy, floor {FLOOR}"
        decisions.append(Decision(*key, method, action, reason))
    return decisions


def to_policy(decisions: list[Decision], site_type: str) -> dict:
    """The ``policy`` part of a site type's recipe (systemdesign 5)."""
    return {d.step: {"method": d.method, "reason": d.reason}
            for d in decisions if d.site_type == site_type and d.method}
