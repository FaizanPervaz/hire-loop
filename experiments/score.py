"""Score run logs against the expected-answer sheets (experiments.md 5). Never writes to a log.

    python -m experiments.score runs/ [--expected evidence/expected] [--out evidence/experiments]
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from experiments.common import ROOT, write_result
from hireloop.report import COUNTED, summarise_run
from hireloop.runlog import read_run
from hireloop.text import normalise

_COUNTED_RUNS_WORDS = ("empty_or_declining", "open", "written")  # experiments.judge scores those sheets
VERDICTS = ("right", "wrong", "left_blank", "stopped_correctly", "not_checked")


def _plain(value) -> str:
    return " ".join(str(value).split()).casefold()


def _same(actual: str, expected: str) -> bool:
    if _plain(actual) == _plain(expected):
        return True
    # A phone country box shows only "+1" once chosen.
    if re.fullmatch(r"\+\d+", actual.strip()):
        return expected.replace(" ", "").endswith(actual.strip())
    # A phone number may be reformatted by the page: the national digits must all be there.
    if re.fullmatch(r"\+?[\d\s().-]+", expected):
        have, want = re.sub(r"\D", "", actual), re.sub(r"\D", "", expected)
        return len(have) >= 10 and want.endswith(have)
    return False


def _filled_is_right(check: str, expected: list, actual, control) -> str:
    """The verdict on a value the page holds."""
    if check in ("blank", "stop"):
        return "wrong"
    if check not in ("equals", "one_of", "file"):
        return "not_checked"  # by_person, or a check this script does not know
    if actual is True:  # a ticked box says yes to its own statement; in a group it does not say which
        if control != "checkbox":
            return "not_checked"
        return "wrong" if any(_plain(e) == "no" for e in expected) else "right"
    values = actual if isinstance(actual, list) else [actual]
    if not all(any(_same(str(v), e) for e in expected) for v in values):
        return "wrong"
    if check == "equals" and not all(any(_same(str(v), e) for v in values) for e in expected):
        return "wrong"
    return "right"


def _sheet_for(start: dict, sheets: list[dict]) -> dict | None:
    job = start.get("job") or {}
    ident = tuple(str(job.get(k)) for k in ("site_type", "company", "job_id"))
    for sheet in sheets:
        if tuple(str(sheet.get(k)) for k in ("site_type", "company", "job_id")) == ident:
            return sheet
    # Hand trials log an address and no job.
    return next((s for s in sheets if s["url"] == start.get("url")), None)


def score_run(path: Path | str, sheets: list[dict]) -> dict:
    """One run's verdicts. `counts` is None when no sheet covers the job."""
    lines, damaged = read_run(path)
    start = next((x for x in lines if x.get("event") == "run_start"), {})
    end = next((x for x in lines if x.get("event") == "run_end"), None)
    summary = summarise_run(path)
    out = {**{k: summary[k] for k in ("outcome", "helped", "ai_calls", "total_tokens", "tokens_known")},
           "run_id": Path(path).stem, "agent": start.get("agent"), "counts": None, "legal": None,
           "ended_early": end is None or damaged or end.get("outcome") != "ready", "rows": [], "not_on_sheet": []}
    sheet = _sheet_for(start, sheets)
    if sheet is None:
        return out
    company = (start.get("job") or {}).get("company_name") or sheet["company"]
    steps = [x for x in lines if x.get("event") == "step"]
    keys = [normalise(q["label"], company) for q in sheet["questions"]]

    def keyed(target) -> str:
        # The agents log keys, which do not all survive normalising twice; hand trials log the label.
        return target if target in keys else normalise(str(target), company)

    seen = {keyed(x.get("target")) for x in steps if x.get("kind") in ("understand", "answer", "fill")}
    fills: dict[str, list] = {}
    for step in steps:
        if step.get("kind") == "fill":
            key = keyed(step.get("target"))
            fills.setdefault(key, []).append(step.get("detail") or {})
    reason = str((end or {}).get("reason") or "")
    stopped_on = normalise(reason.split(": ", 1)[1], company) if ": " in reason else ""

    cut = len(reason) >= 300  # the agent cuts a stop reason there
    # A repair fills a field again: only the last value per field with this label stands.
    queues = {key: values[-keys.count(key):] for key, values in fills.items() if key in keys}
    # One label on several rows with fewer values than rows: which row a value belongs to is unknown.
    unsure = {key for key, values in queues.items() if len(values) < keys.count(key) and len(
        {json.dumps([q.get("check"), q.get("expected")]) for q, k in zip(sheet["questions"], keys) if k == key}) > 1}
    for question, key in zip(sheet["questions"], keys):
        check, expected = question.get("check"), question.get("expected") or []
        detail = queues[key].pop(0) if queues.get(key) else None
        actual = (detail or {}).get("actual")
        if key in unsure or (detail is not None and actual is None):  # no readback: nothing to judge
            verdict = "not_checked"
        elif actual not in (None, "", [], False, "file name not shown"):
            verdict = _filled_is_right(check, expected, actual, detail.get("control"))
        elif check == "stop" and stopped_on and (key == stopped_on or (cut and key.startswith(stopped_on))):
            verdict = "stopped_correctly"
        elif key not in seen and key not in fills:
            verdict = "not_checked"  # never reached, or the page words it differently
        elif check == "blank" or "" in expected:  # the sheet says it may stay empty
            verdict = "right"
        else:
            verdict = "left_blank"
        out["rows"].append({"label": question["label"], "legal": bool(question.get("legal")), "check": check,
                            "expected": expected, "actual": actual, "verdict": verdict})
    steps_only = {normalise(x, "") for x in ("page", "submit")}
    out["not_on_sheet"] = sorted((seen | set(fills)) - set(keys) - steps_only)
    for name, rows in (("counts", out["rows"]), ("legal", [r for r in out["rows"] if r["legal"]])):
        found = Counter(r["verdict"] for r in rows)
        out[name] = {v: found[v] for v in VERDICTS}
    return out


def scoreboard(runs: list[dict]) -> dict:
    """Per counted agent: what share of runs cost nothing, finished alone, and how many answers were wrong."""
    board = {}
    for agent in COUNTED:
        mine = [r for r in runs if r["agent"] == agent]
        if not mine:
            continue
        judged = [r for r in mine if r["counts"] and any(n for v, n in r["counts"].items() if v != "not_checked")]
        board[agent] = {
            "runs": len(mine),
            # A crashed run may have had a call in flight, so it never counts as free.
            "zero_call": sum(r["ai_calls"] == 0 and r["tokens_known"] for r in mine),
            "completed_alone": sum(r["outcome"] == "ready" and not r["helped"] for r in mine),
            "mean_tokens": round(sum(r["total_tokens"] for r in mine) / len(mine)),
            "tokens_known": all(r["tokens_known"] for r in mine),
            "scored_runs": len(judged),
            "wrong": sum(r["counts"]["wrong"] for r in judged),
            "legal_wrong": sum(r["legal"]["wrong"] for r in judged),
        }
    return board


def scoreboard_text(board: dict) -> str:
    lines = []
    for agent, b in board.items():
        n, least = b["runs"], "" if b["tokens_known"] else "at least "
        wrong = "not checked" if not b["scored_runs"] else (
            f"{b['wrong']} (legal {b['legal_wrong']}) in {b['scored_runs']}/{n} runs checked")
        lines.append(f"{agent}: {n} runs | zero-call {b['zero_call']}/{n} ({b['zero_call'] / n:.0%}) | "
                     f"completed alone {b['completed_alone']}/{n} ({b['completed_alone'] / n:.0%}) | "
                     f"mean tokens {least}{b['mean_tokens']} | wrong answers {wrong}")
    return "\n".join(lines) or "no learn or baseline runs"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m experiments.score")
    parser.add_argument("runs")
    parser.add_argument("--expected", default=ROOT / "evidence" / "expected")
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    sheet_paths = sorted(Path(args.expected).glob("*.json"))
    logs = sorted(Path(args.runs).glob("*.jsonl"))
    if not sheet_paths or not logs:
        raise SystemExit(f"nothing to score: {len(logs)} run logs, {len(sheet_paths)} sheets")
    sheets = [json.loads(p.read_text(encoding="utf-8")) for p in sheet_paths]
    newer = {q.get("check") for sheet in sheets for q in sheet.get("questions", [])} & set(_COUNTED_RUNS_WORDS)
    if newer:  # they would all read "not_checked", and a value in a box that must stay empty would pass
        raise SystemExit(f"these sheets are of the counted runs ({', '.join(sorted(newer))}): use experiments.pair_row")
    runs = [r for r in (score_run(p, sheets) for p in logs) if r["agent"] != "experiment"]
    board = scoreboard(runs)
    path = write_result(args.out, "score", sheet_paths + logs, {"scoreboard": board, "runs": runs})
    for run in runs:
        early = " (ended early)" if run["ended_early"] else ""
        if run["not_on_sheet"]:
            early += f", {len(run['not_on_sheet'])} not on the sheet"
        print(run["run_id"], run["agent"], "no sheet" if run["counts"] is None else
              f"{run['counts']} legal wrong {run['legal']['wrong']}{early}")
    print(scoreboard_text(board))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
