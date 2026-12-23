"""E5 on real AI replies: what does the do-not-reuse guard change? No AI call, no browser.

    python -m experiments.guard_replay [--out evidence/experiments]

Replays the recorded full-call replies of ``tiny_compare`` (``runs/experiments/*full-compare*``):
the AI's own words, before any guard saw them. Each reply is judged twice.

reading   all five parts equal the hand label = right; a claim that differs = wrong.
answer    what the test profile would answer from the reading, against what it answers from the label.
          A different answer, or an answer where the label allows none, is a wrong answer.
          Offered options are not in the tuning file, so option matching is not part of this.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.common import PARTS, ROOT, rows, write_result
from experiments.meaning_eval import fields, verdict
from hireloop import profile as profiles
from hireloop.meanings import KINDS, UNKNOWN, guard
from hireloop.types import Answer, Field, Job, Meaning, Option

TUNING = ROOT / "tests" / "data" / "questions_tuning.jsonl"
NO_CLAIM = ("unknown", "custom")
STATUS = frozenset("""work_authorized needs_sponsorship authorized_without_sponsorship authorized_countries visa_type
    visa_expiry sponsorship_type citizenship permanent_residency export_control sanctioned_country""".split())
JOB = Job(url="", site_type="greenhouse", company="x", company_name="X", job_id="1", country="US")


def recorded(logs: list[Path]) -> list[tuple[str, Meaning]]:
    """(label, the AI's reading) in the order sent. A question without a usable reply is `UNKNOWN`."""
    found = []
    for path in logs:
        for line in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            if line["event"] != "ai_call":
                continue
            replies = {a["n"]: a["meaning"] for a in json.loads(line["reply"])["answers"]} if line["ok"] else {}
            for question in json.loads(line["prompt"])["questions"]:
                parts = replies.get(question["n"])
                claim = parts and parts["meaning"] not in NO_CLAIM and parts["meaning"] in KINDS
                found.append((question["label"], Meaning(*(parts.get(p) for p in PARTS)) if claim else UNKNOWN))
    return found


def pair(data: list[dict], replies) -> list[tuple[dict, Field, Meaning]]:
    """Each reply with its labelled question. The replies follow the order of the file."""
    known, position, out = list(zip(data, fields(data))), 0, []
    for label, reading in replies:
        while known[position][0]["label"].strip() != label:
            position += 1
        out.append((*known[position], reading))
        position += 1
    return out


def answered(profile, meaning: Meaning, label: str) -> str | None:
    """What the profile answers to this meaning, or None."""
    if meaning.meaning in NO_CLAIM:
        return None
    found = profile.answer(meaning, JOB, label)
    return found.canonical if isinstance(found, Answer) else None


def judge(profile, row: dict, reading: Meaning) -> tuple[str, str]:
    """(verdict on the reading, verdict on the answer it leads to)."""
    truth = Meaning(*(row["record"][p] for p in PARTS))
    got, wanted = answered(profile, reading, row["label"]), answered(profile, truth, row["label"])
    answer = "none" if got is None else "right" if got == wanted else "wrong"
    return "unknown" if reading == UNKNOWN else verdict(reading, row["record"]), answer


def layers(field: Field, reading: Meaning) -> dict[str, Meaning]:
    """The reading as it stands without protection, with the guard, and with the stop rule on top or alone."""
    kept = guard(field, reading) if reading != UNKNOWN else UNKNOWN
    stop = lambda m: UNKNOWN if m.meaning in STATUS else m  # noqa: E731
    return {"nothing": reading, "guard": kept, "stop rule": stop(reading), "guard and stop rule": stop(kept)}


def unread_label() -> dict:
    """The false answer of our own runs: a reading saved under the label "yes", then met on a legal question."""
    saved = json.loads((ROOT / "tests" / "data" / "bad_cache" / "versions" / "5.json").read_text(encoding="utf-8"))
    entry = saved["questions"]["yes"][0]["meaning"]
    met = Field(key="yes", label="Yes", control="radio", required=True, options=(Option("Yes"), Option("No")))
    return {"saved": entry, "guard_lets_it_through": guard(met, Meaning(**entry)) != UNKNOWN}


def main(argv: list[str] | None = None) -> None:
    """Print and save the counts."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    parser.add_argument("--runs", type=Path, default=ROOT / "runs" / "experiments")
    parser.add_argument("--profile", default=ROOT / "profiles" / "test.json")
    args = parser.parse_args(argv)
    logs = sorted(args.runs.glob("*full-compare*.jsonl"))
    pairs = pair(rows(TUNING), recorded(logs))
    profile = profiles.load(args.profile)
    items = []
    for row, field, reading in pairs:
        truth = row["record"]["meaning"]
        group = "work status" if truth in STATUS or reading.meaning in STATUS else \
            "other legal" if "legal" in (KINDS.get(truth), KINDS.get(reading.meaning)) else \
            "consent" if "consent" in (KINDS.get(truth), KINDS.get(reading.meaning)) else "other"
        items.append({"company": row["company"], "label": row["label"], "group": group, "expected": row["record"],
                      "ai": {p: getattr(reading, p) for p in PARTS},
                      "verdicts": {name: judge(profile, row, m) for name, m in layers(field, reading).items()}})
    counts = {}
    for group in ("all", "work status", "other legal", "consent", "other"):
        chosen = [i for i in items if group in ("all", i["group"])]
        counts[group] = {name: {"questions": len(chosen),
                                "reading": dict(Counter(i["verdicts"][name][0] for i in chosen)),
                                "answer": dict(Counter(i["verdicts"][name][1] for i in chosen))}
                         for name in items[0]["verdicts"]}
        print(f"\n{group}: {len(chosen)} questions")
        for name, c in counts[group].items():
            r, a = c["reading"], c["answer"]
            print(f"  {name:20} reading right {r.get('correct', 0):3} wrong {r.get('wrong', 0):3} none "
                  f"{r.get('unknown', 0):3} | answer right {a.get('right', 0):3} WRONG {a.get('wrong', 0):3} "
                  f"none {a.get('none', 0):3}")
    lost = [i for i in items if i["verdicts"]["nothing"][1] == "right" and i["verdicts"]["guard"][1] == "none"]
    case = unread_label()
    print(f"\nright answers the guard refused: {len(lost)}\nsaved 'yes' on a legal question, let through: "
          f"{case['guard_lets_it_through']}")
    print(write_result(args.out, "guard_replay", [TUNING, args.profile, *logs],
                       {"questions": len(items), "counts": counts, "right_answers_refused": len(lost),
                        "unread_label": case, "items": items}))


if __name__ == "__main__":
    main()
