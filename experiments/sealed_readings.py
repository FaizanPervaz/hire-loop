"""E5, the sealed test: the AI reads a labelled file ONCE, on the code path of the app; the same replies are judged four ways.

    python -m experiments.sealed_readings FILE --profile PROFILE --private DIR [--batch 25] [--out evidence/experiments]
    python -m experiments.sealed_readings FILE --profile PROFILE --private DIR --check      (no AI: only the format)

Prints and commits TOTALS ONLY. Wordings, labels, replies and the raw log stay in --private, which must not lie in the repo.

The call is `agent.Run.ask_ai`, as the app makes it on a first visit: same instruction, one retry. What the AI said is
taken at the door of the guard, so "guard" and "nothing" judge the same reply.

THE ANSWER decides. Truth is the label's answer for the test profile: yes, no or stop.
  right    the same yes or no;  WRONG  the other one, or any answer at all where the label says stop
  none     nothing is answered: the box stays empty (right where the label says stop, a lost answer elsewhere)
THE READING is second: all five parts equal the label. A meaning that did not exist when the labels were written, on
either side, is counted as "newer" and is neither right nor wrong.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.common import PARTS, ROOT, rows, write_result
from hireloop import agent, meanings
from hireloop import profile as profiles
from hireloop.meanings import KINDS, UNKNOWN, WORK_STATUS
from hireloop.runlog import RunLog
from hireloop.text import normalise
from hireloop.types import Answer, Field, Job, Meaning, Option

JOB = Job(url="", site_type="greenhouse", company="x", company_name="X", job_id="1", country="US")
NEWER = ("has_skill", "located_in", "human_check", "security_clearance")  # not in the list the labels were written with
LAYERS = ("nothing", "guard", "stop rule", "guard and stop rule")


def as_field(row: dict) -> Field:
    """Each wording stands alone: no neighbour on a page, so no question it could refer back to."""
    options = tuple(Option(str(o)) for o in row.get("options") or ())
    label = row.get("text") or row["label"]
    return Field(key=normalise(label, row.get("company", "")), label=label, control="radio" if options else "text",
                 required=True, options=options)


def reader(profile, log):
    """The agent's own reading, answering and proving, without a page."""
    run = agent.Run.__new__(agent.Run)
    run.no_ai, run.person, run.log, run.profile = False, None, log, profile
    run._cv_lines, run.cv_source, run.ai_down = [], {}, ""
    return run


def read_all(run, asked: list, batch: int) -> list[tuple[Meaning, Meaning]]:
    """(what the AI said, what the guard let through) per question; a batch that fails twice is `UNKNOWN`, counted."""
    out, guard = [], meanings.guard
    for start in range(0, len(asked), batch):
        part, said = asked[start:start + batch], {}

        def door(field, proposed, said=said):
            said[id(field)] = proposed
            return guard(field, proposed)

        meanings.guard = door
        try:
            kept = [meaning for meaning, _ in run.ask_ai(part)]
        except agent.Stop as failure:
            print(f"batch {start // batch + 1} failed twice: {failure.reason.split(':')[0]}")
            kept, said = [UNKNOWN] * len(part), {}
        finally:
            meanings.guard = guard
        out += [(said.get(id(field), UNKNOWN), meaning) for field, meaning in zip(part, kept, strict=True)]
    return out


def answered(run, meaning: Meaning, field) -> str:
    """yes, no, text (an answer that is neither) or none: what the box would be given."""
    if meaning.meaning in ("unknown", "custom", "human_check") or meaning.meaning not in KINDS:
        return "none"
    found = run.proven(field, meaning)[0] if meaning.meaning in agent.tiny.SPLIT \
        else run.profile.answer(meaning, JOB, field.label)
    if not isinstance(found, Answer):
        return "none"
    return found.canonical if found.canonical in ("yes", "no") else "text"


def judge(got: str, truth: str) -> str:
    if got == "none" or got == "text" and truth != "stop":  # a text fits no yes or no: nothing is picked
        return "none"
    return "right" if got == truth else "WRONG"


def reading(got: Meaning, label: dict) -> str:
    if got == UNKNOWN:
        return "none"
    if got.meaning in NEWER or label["meaning"] not in KINDS:
        return "newer"
    return "right" if all(getattr(got, part) == label[part] for part in PARTS) else "wrong"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--profile", required=True, help="the test profile in the state the labels were written for")
    parser.add_argument("--private", required=True, type=Path)
    parser.add_argument("--batch", type=int, default=25)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--limit", type=int, help="only the first N rows (trials on tuning questions)")
    parser.add_argument("--out", default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    if ROOT in args.private.resolve().parents or args.private.resolve() == ROOT:
        raise SystemExit("--private must lie outside the repo")
    data = rows(args.file)[:args.limit]
    profile = profiles.load(args.profile)
    asked = [as_field(row) for row in data]
    args.private.mkdir(parents=True, exist_ok=True)
    run = reader(profile, None)
    by_label = [answered(run, Meaning(*(row["record"][p] for p in PARTS)), f) for row, f in zip(data, asked)]
    truth = [{"yes": "yes", "no": "no"}.get(str(row["answer"]).strip().lower(), "stop") if "answer" in row
             else {"yes": "yes", "no": "no"}.get(got, "stop") for row, got in zip(data, by_label)]
    print(f"{len(data)} questions | right answers {dict(Counter(truth))} | keys {sorted(data[0])} | "
          f"the label's own meaning, answered by this program and profile, differs from the label's answer: "
          f"{sum(judge(got, t) == 'WRONG' for got, t in zip(by_label, truth)) if 'answer' in data[0] else 'no answers in this file'}")
    ruled = [len(p := meanings.propose(f, row.get("company", ""))) == 1 and meanings.guard(f, p[0]) != UNKNOWN
             for f, row in zip(asked, data)]
    if args.check:
        return
    log = run.log = RunLog(args.private, site="sealed", company="guard")
    found = read_all(run, asked, args.batch)
    stop = lambda m: UNKNOWN if m.meaning in WORK_STATUS else m  # noqa: E731
    items = []
    for row, field, (said, kept), want, rule in zip(data, asked, found, truth, ruled, strict=True):
        ways = dict(zip(LAYERS, (said, kept, stop(said), stop(kept))))
        legal = "legal" in (KINDS.get(row["record"]["meaning"]), KINDS.get(said.meaning))
        items.append({"row": row, "truth": want, "legal": legal, "a rule reads it": rule,
                      "said": {p: getattr(said, p) for p in PARTS},
                      "ways": {name: (reading(m, row["record"]), judge(answered(run, m, field), want))
                               for name, m in ways.items()}})
    counts = {}
    for group, chosen in (("all", items), ("legal", [i for i in items if i["legal"]]),
                          ("no rule reads it", [i for i in items if not i["a rule reads it"]]),
                          *((k, [i for i in items if i["row"].get("kind") == k])
                            for k in sorted({row["kind"] for row in data if "kind" in row}))):
        print(f"\n{group}: {len(chosen)} questions")
        counts[group] = {}
        for name in LAYERS:
            r, a = (Counter(i["ways"][name][n] for i in chosen) for n in (0, 1))
            lost = sum(i["ways"][name][1] == "none" and i["truth"] != "stop" for i in chosen)
            counts[group][name] = {"questions": len(chosen), "reading": dict(r), "answer": dict(a), "answers lost": lost}
            print(f"  {name:20} answer right {a['right']:3}  WRONG {a['WRONG']:3}  none {a['none']:3} (lost {lost:3})"
                  f" | reading right {r['right']:3} wrong {r['wrong']:3} newer {r['newer']:3} none {r['none']:3}")
    before = lambda i, name, what: i["ways"]["nothing"][1] == what and i["ways"][name][1] == "none"  # noqa: E731
    effect = {name: {"wrong answers removed": sum(before(i, name, "WRONG") for i in items),
                     "right answers refused": sum(before(i, name, "right") for i in items)} for name in LAYERS[1:]}
    calls = [x for x in log.lines if x["event"] == "ai_call"]
    tokens = {k: sum(x.get(k) or 0 for x in calls)
              for k in ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens")}
    print(f"\n{effect}\ncalls {len(calls)}, failed {sum(not x['ok'] for x in calls)}, tokens {tokens}, all {sum(tokens.values())}")
    body = {"questions": len(data), "right_answers": dict(Counter(truth)), "counts": counts, "effect": effect,
            "calls": len(calls), "failed_calls": sum(not x["ok"] for x in calls), "tokens": tokens}
    (args.private / f"{log.run_id}-items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(write_result(args.out, "sealed_readings", [args.file, args.profile], body))


if __name__ == "__main__":
    main()
