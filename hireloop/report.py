"""``report``: totals from raw run logs only (spec 6). No run is ever left out."""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean

from hireloop.runlog import read_run, totals


COUNTED = ("baseline", "learn")
_OTHER_NAMES = {"hand": "hand trials", "experiment": "experiment runs"}


def summarise_run(path) -> dict:
    """One run's numbers. A damaged log or one with no run_end counts as crashed."""
    lines, damaged = read_run(path)
    start = next((x for x in lines if x.get("event") == "run_start"), {})
    end = next((x for x in lines if x.get("event") == "run_end"), None)
    job = start.get("job") or {}
    crashed = end is None or damaged
    if end is not None and isinstance(end.get("duration_ms"), (int, float)):
        seconds = end["duration_ms"] / 1000
    else:
        seconds = _span(lines)
    return {
        "run_id": Path(path).stem,
        "agent": start.get("agent") or "unknown",
        "site_known": start.get("site_known"),
        "known_from": start.get("known_from"),
        "job": "/".join(str(job[k]) for k in ("site_type", "company", "job_id") if job.get(k))
        or start.get("url") or "unknown",
        "outcome": "crashed" if crashed else end.get("outcome") or "failed",
        "seconds": seconds,
        "helped": any(x.get("event") == "human_help" for x in lines),
        "wrong_answers": None if end is None else end.get("wrong_answers"),
        "path_hash": None if end is None else end.get("path_hash"),
        **totals(lines),
        "essay_tokens": totals([x for x in lines if str(x.get("purpose")).startswith("essay")])["total_tokens"],
        # A call in flight when a run died has no line, so its sums are "at least".
        **({"tokens_known": False} if crashed else {}),
    }


def _span(lines: list[dict]) -> float:
    try:
        first, last = (datetime.fromisoformat(x["ts"]) for x in (lines[0], lines[-1]))
    except (IndexError, KeyError, TypeError, ValueError):
        return 0.0
    return (last - first).total_seconds()


def _average(runs: list[dict]) -> tuple[float, float | None, bool]:
    """Mean tokens and cost per run, and whether every count is known."""
    costs = [r["list_cost_usd"] for r in runs]
    cost = None if None in costs else mean(costs)
    return mean(r["total_tokens"] for r in runs), cost, all(r["tokens_known"] for r in runs)


def _row(name: str, runs: list[dict]) -> list[str]:
    tokens, cost, known = _average(runs)
    least = "" if known else "at least "
    wrong = [r["wrong_answers"] for r in runs if isinstance(r["wrong_answers"], int)]
    unchecked = len(runs) - len(wrong)
    if not wrong:
        wrong_text = "not checked"
    else:
        wrong_text = str(sum(wrong)) + (f" ({unchecked} runs not checked)" if unchecked else "")
    ready = sum(r["outcome"] == "ready" for r in runs)
    return [
        name,
        str(len(runs)),
        f"{least}{tokens:.0f}",
        f"{least}{mean(r['essay_tokens'] for r in runs):.0f}",
        "unknown" if cost is None else f"{least}${cost:.4f}",
        f"{ready}/{len(runs)} ({ready / len(runs):.0%})",
        f"{mean(r['seconds'] for r in runs):.1f}",
        wrong_text,
        str(sum(r["helped"] for r in runs)),
    ]


def _saving(label: str, now: list[dict], before: list[dict]) -> str:
    if not now or not before:
        return f"{label}: not available (needs both kinds of run)"
    now_tokens, _, now_known = _average(now)
    before_tokens, _, before_known = _average(before)
    if not (now_known or before_known):
        return f"{label}: unknown (token counts are missing on both sides)"
    if not before_tokens:
        return f"{label}: not available (the compared runs used no tokens)"
    # A side with missing counts is a lower bound, which bounds the saving one way.
    bound = "at least " if not before_known else "at most " if not now_known else ""
    return f"{label}: {bound}{1 - now_tokens / before_tokens:.1%} of tokens ({len(now)} runs against {len(before)})"


def render(runs: list[dict]) -> str:
    """The report text for summarised runs."""
    header = ["runs of", "runs", "tokens/run", "essay tokens/run (in the total)", "list-price equivalent/run", "success",
              "seconds/run", "wrong answers", "runs a person helped"]
    agents = sorted({r["agent"] for r in runs})
    table = [header] + [_row(a, [r for r in runs if r["agent"] == a]) for a in agents]
    widths = [max(len(row[i]) for row in table) for i in range(len(header))]
    out = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in table]

    learn = [r for r in runs if r["agent"] == "learn"]
    first = [r for r in learn if r["site_known"] is False]
    # Known from another person's learning: neither a first run nor a repeat of this person's.
    repeat = [r for r in learn if r["site_known"] is True and not r.get("known_from")]
    baseline = [r for r in runs if r["agent"] == "baseline"]
    shared = {r["job"] for r in repeat} & {r["job"] for r in baseline}
    out += [
        "",
        _saving("saving on repeats against the first run", repeat, first),
        _saving(f"saving on repeats against the baseline, {len(shared)} jobs in both",
                [r for r in repeat if r["job"] in shared], [r for r in baseline if r["job"] in shared]),
        "",
        "distinct path hashes per job (runs):",
    ]
    for agent, job in sorted({(r["agent"], r["job"]) for r in runs}):
        mine = [r for r in runs if (r["agent"], r["job"]) == (agent, job)]
        hashes = {r["path_hash"] for r in mine if r["path_hash"]}
        out.append(f"  {agent} {job}: {len(hashes)} ({len(mine)})")
    bad = [r for r in runs if r["outcome"] != "ready"]
    if bad:
        out += ["", "runs that did not end ready:"]
        out += [f"  {r['run_id']}: {r['outcome']}" for r in bad]
    return "\n".join(out)


def scored(directory: Path) -> dict:
    """Wrong answers per run id from the `score-*.json` results, the newest result winning."""
    found = {}
    for path in sorted(directory.glob("score-*.json")):
        for run in json.loads(path.read_text(encoding="utf-8"))["runs"]:
            counts = run["counts"] or {}
            # A run where no field could be judged stays "not checked", never 0 wrong.
            if any(n for verdict, n in counts.items() if verdict != "not_checked"):
                found[run["run_id"]] = run["counts"]["wrong"]
    return found


def command(args) -> int:
    """Print the report for every ``*.jsonl`` in ``args.runs``."""
    paths = sorted(Path(args.runs).glob("*.jsonl"))
    if not paths:
        print(f"hireloop: no run logs in {args.runs}", file=sys.stderr)
        return 1
    runs, unread, others = [], [], Counter()
    wrong = scored(Path(args.runs).resolve().parent / "evidence" / "experiments")
    for path in paths:
        try:
            run = summarise_run(path)
        except Exception:  # a log of another shape must be named, not stop the report
            unread.append(path.name)
            continue
        run["wrong_answers"] = wrong.get(run["run_id"], run["wrong_answers"])
        if run["agent"] in COUNTED:
            runs.append(run)
        elif run["agent"] == "unknown":
            unread.append(path.name)
        else:
            others[run["agent"]] += 1
    if runs:
        print(render(runs))
    else:
        print("no learn or baseline runs")
    for agent, count in sorted(others.items()):
        print(f"{_OTHER_NAMES.get(agent, agent + ' runs')}, not counted: {count}")
    for name in unread:
        print(f"could not be read: {name}")
    return 0
