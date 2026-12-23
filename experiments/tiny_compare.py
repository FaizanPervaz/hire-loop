"""Compact call against the full reading, on tuning questions no rule reads (required only).

    python -m experiments.tiny_compare [--out evidence/experiments] [--runs runs/experiments]

Both get the label only: the tuning file has no options. A reading is "right" when all five
parts equal the labelled record, "unanswered" when it is unknown or custom, else "wrong".
"""

import argparse
import sys
from types import SimpleNamespace

from experiments.common import PARTS, ROOT, rows, write_result
from hireloop import agent, meanings, tiny
from hireloop.runlog import RunLog, read_run, totals
from hireloop.types import Field, Meaning

TUNING = ROOT / "tests" / "data" / "questions_tuning.jsonl"
CONTROLS = {"input_text": "text", "textarea": "textarea", "multi_value_single_select": "combobox",
            "multi_value_multi_select": "multiselect"}


def score(got: Meaning, record: dict) -> str:
    if got.meaning in ("unknown", "custom"):
        return "right_none" if record["meaning"] in ("unknown", "custom") else "unanswered"
    return "right" if all(getattr(got, p) == record[p] for p in PARTS) else "wrong"


def field(n: int, row: dict) -> Field:
    return Field(key=str(n), label=row["label"].strip(), control=CONTROLS.get(row["control"], "text"), section="",
                 required=True, options=(), options_complete=False, locators=(), frame=())


def batch(runs, name: str, call) -> tuple[list, dict]:
    log = RunLog(runs, site="experiment", company=name, counter=sys.stderr)
    found = call(log)
    log.end(outcome="ready")
    return found, totals(read_run(log.path)[0])


def main(argv=None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    parser.add_argument("--runs", default=ROOT / "runs" / "experiments")
    args = parser.parse_args(argv)
    todo = []
    for n, row in enumerate(rows(TUNING)):
        f = field(n, row)
        if row["required"] and meanings.understand(f, row["company"]) == meanings.UNKNOWN:
            todo.append((f, row))
    sendable = [(f, row) for f, row in todo if not tiny.refused(f)]

    items = {f.key: {"label": f.label, "record": row["record"], "refused": tiny.refused(f)} for f, row in todo}
    calls = []
    for f, _ in todo:
        items[f.key]["compact"] = score(meanings.UNKNOWN, items[f.key]["record"])
    # One company per call, as in a run: groups of up to four, so sizes 1 to 4 all occur.
    for company in dict.fromkeys(row["company"] for _, row in sendable):
        mine = [(f, row) for f, row in sendable if row["company"] == company]
        for start in range(0, len(mine), 4):
            group = mine[start:start + 4]
            found, used = batch(args.runs, "tiny-compare", lambda log: tiny.read([f for f, _ in group], company, log))
            calls.append({"route": "compact", "questions": len(group), **used})
            for (f, row), (meaning, why) in zip(group, found):
                items[f.key] |= {"compact": score(meaning, row["record"]), "why": why, "compact_got": meaning.meaning}
    for start in range(0, len(todo), 4):
        group = todo[start:start + 4]
        stub = lambda log: agent.Run.ask_ai(SimpleNamespace(no_ai=False, log=log), [f for f, _ in group])
        found, used = batch(args.runs, "full-compare", stub)
        calls.append({"route": "full", "questions": len(group), **used})
        for (f, row), (meaning, _) in zip(group, found):
            items[f.key] |= {"full": score(meaning, row["record"]), "full_got": meaning.meaning}

    scores = {route: {s: sum(i[route] == s for i in items.values())
                      for s in ("right", "right_none", "unanswered", "wrong")} for route in ("compact", "full")}
    path = write_result(args.out, "tiny_compare", [TUNING],
                        {"questions": len(todo), "refused_by_words": len(todo) - len(sendable),
                         "scores": scores, "calls": calls, "items": list(items.values())})
    print(path, len(todo), "questions,", len(sendable), "sent;", scores)


if __name__ == "__main__":
    main()
