"""One row per pair, from the app's folder and the raw logs alone (experiments.md 3). Never writes to them.

    python -m experiments.pair_row APP_FOLDER --repeat R.jsonl --baseline1 B1.jsonl --baseline2 B2.jsonl \\
        --sheets DIR

Job 1 and job 2 are the two applications the app's record holds, with all their rounds. What cannot be computed
is null, shown as "?", never 0. A pair that cannot be judged is refused with the reason, never guessed.
"""

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from experiments.score import _sheet_for, score_run
from hireloop import store
from hireloop.app import view
from hireloop.runlog import TOKEN_FIELDS, read_run, totals
from hireloop.text import normalise

SIDES = ("job1", "job2", "repeat", "baseline1", "baseline2")
DONE = ("completed alone", "completed with help", "completed with the answers given")


class Refused(Exception):
    """The logs do not allow an honest row."""


def _start(lines: list) -> dict:
    return next((x for x in lines if x.get("event") == "run_start"), {})


def _end(lines: list) -> dict | None:
    return next((x for x in lines if x.get("event") == "run_end"), None)


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def applications(folder: Path, apart: set) -> list[list[Path]]:
    """The app's record: each application's rounds. `apart` names the runs given as the repeat or a baseline."""
    database, runs = folder / "hireloop.db", folder / "runs"
    if not database.is_file():
        raise Refused(f"no record of the app in {folder}")
    found: list[tuple[str, list[Path]]] = []
    for record in store.applications(database):
        path = runs / f"{record['run_id']}.jsonl"
        if path.stem in apart:
            continue
        if not path.is_file():
            raise Refused(f"a recorded run has no log: {path.name}")
        # The app's rule: a further run of a link whose last round did not finish is its next round.
        last = next((paths for link, paths in reversed(found) if link == record["link"]), None)
        if last and view.summary(read_run(last[-1])[0])["state"] != "ready":
            last.append(path)
        else:
            found.append((record["link"], [path]))
    known = {path.stem for _, paths in found for path in paths} | apart
    strays = sorted(p.name for p in runs.glob("*.jsonl") if p.stem not in known)
    if strays:
        raise Refused("runs the app's record does not hold: " + ", ".join(strays))
    links = [link for link, _ in found]
    if len(set(links)) != len(links):
        raise Refused("one job was applied for twice: " + ", ".join(sorted(x for x in set(links) if links.count(x) > 1)))
    if len(found) != 2:
        raise Refused(f"a pair is two applications, the folder holds {len(found)}")
    return [paths for _, paths in found]


def person_answers(rounds: list) -> set[str]:
    """The questions open after a round and no longer after the next: the person answered them."""
    open_ = [{question["label"] for question in view.summary(lines)["open"]} for lines in rounds]
    return {label for before, after in zip(open_, open_[1:]) for label in before - after}


def _required(lines: list) -> tuple[int, int] | None:
    """(filled, all) of the required fields the run read; None when its log does not say which were required."""
    held: dict = {}
    for step in (x for x in lines if x.get("event") == "step"):
        detail = step.get("detail") or {}
        if detail.get("required") is True:
            key = (step.get("page"), step.get("target"), detail.get("occurrence", 0))
            if step.get("kind") in ("fill", "rescan"):
                held[key] = bool(step.get("ok"))
            else:
                held.setdefault(key, False)
    return (sum(held.values()), len(held)) if held else None


def _seconds_between(before: list, after: list) -> float:
    stamp = lambda line: datetime.fromisoformat(line["ts"].replace("Z", "+00:00"))  # noqa: E731
    return (stamp(after[0]) - stamp(before[-1])).total_seconds()


def side(paths: list, sheets: list, baseline: bool = False) -> dict:
    """One application (or one baseline run) over all its rounds."""
    rounds = []
    for path in paths:
        lines, damaged = read_run(path)
        if damaged or _end(lines) is None:
            raise Refused(f"a run without run_end: {path.name}")
        rounds.append(lines)
    last, every = rounds[-1], [line for lines in rounds for line in lines]
    start, end, used = _start(last), _end(last), totals(every)
    job = start.get("job") or {}
    answered = set() if baseline else person_answers(rounds)
    helped = bool(answered) or any(x.get("event") == "human_help" for x in every)
    reason = end.get("reason")
    if end.get("outcome") == "ready":
        result = "completed with help" if helped else \
            "completed with the answers given" if start.get("answers_given") else "completed alone"
    else:
        several = str(reason).startswith("Next not pressed") or "tested up to page" in str(reason)
        result = "page 1 of several" if several else "not completed"
    scores = [score_run(path, sheets) for path in paths]  # a wrong value of any round counts, once per question
    wrong = None
    if scores[-1]["counts"] is not None:
        theirs = {normalise(label, "") for label in answered}
        rows = {normalise(r["label"], "") for scored in scores for r in scored["rows"] if r["verdict"] == "wrong"}
        wrong = {"agent": len(rows - theirs), "person": len(rows & theirs)}
    required = _required(last)
    reused = {x.get("target") for x in last if x.get("event") == "step" and x.get("kind") == "fill" and x.get("ok")} \
        & {x.get("target") for x in last if x.get("event") == "step" and x.get("kind") == "answer"
           and x.get("method") == "answer_book"}
    reused = {t for t in reused if normalise(str(t), "") not in {normalise(a, "") for a in answered}}
    durations = [_end(lines).get("duration_ms") for lines in rounds]
    try:
        waiting = round(sum(_seconds_between(a, b) for a, b in zip(rounds, rounds[1:])))
    except (KeyError, ValueError):
        waiting = None
    calls = [x for x in every if x.get("event") == "ai_call"]
    return {
        "job": job, "url": start.get("url"), "result": result, "reason": reason, "rounds": len(rounds),
        "tokens": {name: sum(c.get(name) or 0 for c in calls) for name in TOKEN_FIELDS}
        | {"sum": used["total_tokens"], "at_least": not used["tokens_known"]},
        "list_cost_usd": used["list_cost_usd"] if used["tokens_known"] else None,
        "ai_calls": used["ai_calls"], "purposes": dict(Counter(c.get("purpose") for c in calls)),
        "seconds": None if None in durations else round(sum(durations) / 1000), "seconds_waiting": waiting,
        "required_filled": required and required[0], "required_all": required and required[1],
        # The baseline cannot ask anybody: not a number of answers.
        "new_answers": None if baseline else len(answered), "answers_used_again": None if baseline else len(reused),
        "wrong": wrong, "path_hash": end.get("path_hash"),
    }


def saving(job2: dict, before: dict, name: str) -> dict:
    """Only between two completed runs whose tokens are all counted."""
    for label, run in (("job 2", job2), (name, before)):
        if run["result"] not in DONE:
            return {"percent": None, "why_not": f"{label} is not completed"}
        if run["tokens"]["at_least"]:
            return {"percent": None, "why_not": f"not every token of {label} is counted"}
    if not before["tokens"]["sum"]:
        return {"percent": None, "why_not": f"{name} used no tokens"}
    return {"percent": round(100 * (1 - job2["tokens"]["sum"] / before["tokens"]["sum"]), 1), "why_not": None}


def kind_of(jobs: list, listed: str | None) -> str | None:
    """S1 for two jobs at one company, S2 for two companies; None when nobody says.

    The names the postings state decide; without them ``listed``, the sealed list's word, decides alone. A piece of
    an address is never taken for a company: many companies share /jobs/.
    """
    names = [normalise(str(job.get("company_name") or ""), "") for job in jobs]
    found = ("S1" if names[0] == names[1] else "S2") if all(names) else None
    if listed and found and listed != found:
        raise Refused(f"the list says {listed}, the logs say {found}")
    return listed or found


def row(folder: Path, repeat: Path, baseline1: Path, baseline2: Path, sheet_dir: Path,
        kind: str | None = None) -> dict:
    extra = {"repeat": [Path(repeat)], "baseline1": [Path(baseline1)], "baseline2": [Path(baseline2)]}
    missing = [str(p) for paths in extra.values() for p in paths if not p.is_file()]
    if missing:
        raise Refused("no such log: " + ", ".join(missing))
    job1, job2 = applications(Path(folder), {p.stem for paths in extra.values() for p in paths})
    logs = {"job1": job1, "job2": job2} | extra
    sheet_files = sorted(Path(sheet_dir).glob("*.json"))
    sheets = [json.loads(p.read_text(encoding="utf-8")) for p in sheet_files]
    starts = {name: [_start(read_run(p)[0]) for p in paths] for name, paths in logs.items()}
    for name in SIDES:
        if _sheet_for(starts[name][-1], sheets) is None:
            raise Refused(f"no answer sheet for {name}: {starts[name][-1].get('url')}")
    shas = {s.get("git_sha") for every in starts.values() for s in every}
    if len(shas) != 1 or shas & {None, "unknown"}:
        raise Refused("the runs are not all of one version: " + ", ".join(sorted(map(str, shas))))
    for name, of in (("repeat", "job2"), ("baseline1", "job1"), ("baseline2", "job2")):
        if starts[name][0].get("url") != starts[of][0].get("url"):
            raise Refused(f"{name} is not a run of {of}")
    for name in SIDES:
        wanted = "baseline" if name.startswith("baseline") else "learn"
        others = {s.get("agent") for s in starts[name]} - {wanted}
        if others:
            raise Refused(f"{name} holds a run of another agent: {', '.join(sorted(map(str, others)))}")
    sides = {name: side(paths, sheets, name.startswith("baseline")) for name, paths in logs.items()}
    one, two = sides["job1"], sides["job2"]
    companies = [one["job"].get("company_name"), two["job"].get("company_name")]
    against_first = saving(two, one, "job 1")
    return {
        "pair": kind_of([one["job"], two["job"]], kind),
        "system": one["job"].get("site_type"), "host": urlsplit(one["url"]).hostname, "companies": companies,
        "urls": [one["url"], two["url"]], "git_sha": shas.pop(),
        "sha256": {"profile": sorted({s.get("profile_sha256") for every in starts.values() for s in every} - {None}),
                   "sheets": {p.name: _file_hash(p) for p in sheet_files},
                   "logs": {p.name: _file_hash(p) for paths in logs.values() for p in paths}},
        "sides": {name: {k: v for k, v in run.items() if k != "job"} for name, run in sides.items()},
        "saving": {"against_job1": against_first, "against_baseline2": saving(two, sides["baseline2"], "baseline 2"),
                   "job2_calls": two["ai_calls"], "job2_new_answers": two["new_answers"]},
        "goal_95": "not counted" if against_first["percent"] is None
        else "yes" if against_first["percent"] >= 95 else "no",
        "zero_calls": "yes" if two["ai_calls"] == 0 else "no",
    }


def _show(value) -> str:
    return "?" if value is None else str(value)


HEADER = ("pair", "system", "companies", "job 1", "job 2", "repeat", "baseline 1", "baseline 2",
          "saving vs job 1 %", "saving vs baseline 2 %", "95 % goal", "zero calls")


def table(found: dict) -> str:
    """The row under its column names."""
    return "\n".join(["| " + " | ".join(HEADER) + " |", "|" + "---|" * len(HEADER), line(found)])


def line(found: dict) -> str:
    cells = [_show(found["pair"]), _show(found["system"]), " / ".join(_show(c) for c in found["companies"])]
    for name in SIDES:
        run = found["sides"][name]
        least = "at least " if run["tokens"]["at_least"] else ""
        wrong = run["wrong"] or {"agent": None, "person": None}
        cells.append(f"{run['result']}, {least}{run['tokens']['sum']} tok, ${_show(run['list_cost_usd'])}, "
                     f"{run['ai_calls']} calls, {_show(run['seconds'])} s, rounds {run['rounds']}, "
                     f"required {_show(run['required_filled'])}/{_show(run['required_all'])}, "
                     f"answers {_show(run['new_answers'])} new {_show(run['answers_used_again'])} again, "
                     f"wrong {_show(wrong['agent'])} + {_show(wrong['person'])}")
    cells += [_show(found["saving"][k]["percent"]) for k in ("against_job1", "against_baseline2")]
    cells += [found["goal_95"], found["zero_calls"]]
    return "| " + " | ".join(cells) + " |"


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_row", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    for name in ("repeat", "baseline1", "baseline2", "sheets"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--kind", choices=("S1", "S2"), help="as the sealed list names this pair")
    args = parser.parse_args(argv)
    try:
        found = row(args.folder, args.repeat, args.baseline1, args.baseline2, args.sheets, args.kind)
    except Refused as why:
        print(f"refused: {why}")
        return 1
    print(table(found))
    print(json.dumps(found, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
