"""One row per pair, or one job, from the app's folder, the raw logs and the sheets (experiments.md 3).

    python -m experiments.pair_row APP_FOLDER --sheets DIR [--repeat R.jsonl] [--baseline2 B2.jsonl]
    python -m experiments.pair_row --one RUN.jsonl --sheets DIR
    python -m experiments.pair_row --all ROW.txt ROW.txt ...        break-even per portal and over all pairs
    the first two with [--testers VERDICTS.json]; a pair also with [--cv-log LOG] where the CV was read elsewhere

Never writes to what it reads. What cannot be computed is null, shown as "?", never 0. A pair that cannot be
judged is refused with the reason, never guessed.
"""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from experiments import judge
from experiments.judge import Refused
from experiments.score import _sheet_for
from hireloop import store
from hireloop.ai import CV_PURPOSES
from hireloop.app import view
from hireloop.runlog import TOKEN_FIELDS, read_run
from hireloop.text import normalise

# The parts tokens stand in. A purpose in none of them stops the script: nothing is left out of a sum.
PARTS = {"reading": ("understand", "layout"), "work_out": ("essay",), "check": ("essay_check",), "cv": CV_PURPOSES,
         "repair": ("repair",), "baseline": ("baseline_step",)}
NOT_PLANNED = "not planned"
NO_SUCH_PART = "the baseline has no such part"


def _start(lines: list) -> dict:
    return next((x for x in lines if x.get("event") == "run_start"), {})


def _end(lines: list) -> dict | None:
    return next((x for x in lines if x.get("event") == "run_end"), None)


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> list:
    lines, damaged = read_run(path)
    if damaged or _end(lines) is None:
        raise Refused(f"a run without run_end: {path.name}")
    return lines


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


def tokens(calls: list) -> dict:
    """The sum first, then its parts. A call of a purpose nobody named is never dropped: it stops the script."""
    part_of = {purpose: part for part, purposes in PARTS.items() for purpose in purposes}
    unknown = sorted({str(c.get("purpose")) for c in calls} - set(part_of))
    if unknown:
        raise Refused("tokens of a purpose this script does not know: " + ", ".join(unknown))
    parts = dict.fromkeys(PARTS, 0)
    for call in calls:
        parts[part_of[call["purpose"]]] += sum(call.get(name) or 0 for name in TOKEN_FIELDS)
    known = all(c.get("tokens_known") is True and all(c.get(n) is not None for n in TOKEN_FIELDS) for c in calls)
    return {"sum": sum(parts.values())} | parts | {"at_least": not known}


def lost_calls(lines: list) -> list[str]:
    """The kinds of call that got no usable reply and no later one that did."""
    last = {x.get("purpose"): x.get("ok") is True for x in lines if x.get("event") == "ai_call"}
    return sorted(str(purpose) for purpose, fine in last.items() if not fine)


def side(paths: list, sheets: list, baseline: bool = False, extra: list = (), testers: dict | None = None) -> dict:
    """One application (or one baseline run). ``extra``: calls paid for it outside its own runs."""
    rounds = [(path, _read(path)) for path in paths]
    # A run the AI was not there for is repeated once; neither its tokens nor its boxes count.
    repeated = [path.name for path, lines in rounds[:-1] if lost_calls(lines)]
    counted = [(path, lines) for path, lines in rounds if path.name not in repeated]
    path, last = counted[-1]
    start, end = _start(last), _end(last)
    every = [line for _, lines in counted for line in lines]
    job = start.get("job") or {}
    sheet = _sheet_for(start, sheets)
    if sheet is None:
        raise Refused(f"no answer sheet for {path.name}: {start.get('url')}")
    company = job.get("wording_name") or job.get("company_name") or sheet.get("company") or ""
    outside = []
    if len(counted) > 1:
        outside.append(f"{len(counted)} rounds")
    if start.get("answers_given"):
        outside.append(f"{start['answers_given']} answers given for this job")
    if baseline:
        given = (start.get("given") or {}).get("cv_lines")
        if not given:
            raise Refused(f"a baseline run that was not given the lines of the CV is not used: {path.name}")
        boxes = judge.baseline_boxes(last, company)
    else:
        boxes = judge.agent_boxes(last, judge.drafts_of(path))
        if any(b.get("person") for b in boxes):
            outside.append("a person answered")
    # The guard refusing the folder's own CV is a fault of the run's folder, never of who was filling.
    if any("only your own CV" in str((x.get("detail") or {}).get("error")) for x in every if x.get("event") == "step"):
        outside.append("our own guard refused the CV upload (check the folder: pair_folder --check)")
    ours_stopped = next((str((x.get("detail") or {}).get("error")) for x in every if baseline
                         and x.get("event") == "step" and "ControlError" in str((x.get("detail") or {}).get("error"))),
                        None)
    if ours_stopped:  # its box stayed empty by our fault: nothing of this run may make us look better
        outside.append(f"void: our tool stopped the comparison ({ours_stopped})")
    said = (testers or {}).get(path.stem)
    judged = judge.job(sheet, boxes, company, judge.to_the_end(last), said)
    reason = str(end.get("reason") or "")
    if not judged["wrong"] and (reason.startswith("Next not pressed") or "tested up to page" in reason):
        judged["result"] = "page 1 of several"  # a page is never sent for a fictional person
    if baseline:  # its log does not say how it came by a value: neither "proven" nor "0 worked out"
        judged["how"] = None
        if judged["result"].startswith("completed"):
            judged["result"] = "completed, how: not known"
        judged["steps"] = sum(x.get("event") == "ai_call" for x in every)
        judged["given"] = start.get("given")  # sent again at every step: it has no memory
        first = next((x for x in every if x.get("event") == "ai_call"), None)
        judged["first_call"] = first and {"tokens": sum(first.get(n) or 0 for n in TOKEN_FIELDS),
                                          "usd": first.get("list_cost_usd")}
    if ours_stopped:
        judged["result"] = "void: our tool stopped the comparison"
    calls = [x for x in every if x.get("event") == "ai_call"] + list(extra)
    used = tokens(calls)
    costs = [c.get("list_cost_usd") for c in calls]
    durations = [_end(lines).get("duration_ms") for _, lines in counted]
    return judged | {
        "run_ids": [p.stem for p, _ in counted], "job": job, "url": start.get("url"), "reason": end.get("reason"),
        "program_says": end.get("outcome"), "tokens": used,
        "list_cost_usd": None if None in costs or used["at_least"] else sum(costs),
        "list_cost_cv_usd": None if None in costs else sum(c["list_cost_usd"] for c in calls if c["purpose"] == "cv"),
        "started": _start(counted[0][1]).get("ts") or counted[0][1][0].get("ts"),
        "ai_calls": len(calls), "purposes": dict(Counter(c.get("purpose") for c in calls)),
        "calls_failed": sum(c.get("ok") is not True for c in calls), "ai_lost": lost_calls(every + list(extra)),
        "picked": any((x.get("detail") or {}).get("picked") for x in every if x.get("event") == "step"),
        "repeated_without_ai": repeated, "outside_the_plan": outside,
        "seconds": None if None in durations else round(sum(durations) / 1000),
        "human_help": sum(x.get("event") == "human_help" for x in every), "path_hash": end.get("path_hash"),
    }


def _percent(job2: int, before: int, name: str) -> dict:
    if not before:
        return {"percent": None, "why_not": f"{name} used no tokens"}
    return {"percent": round(100 * (1 - job2 / before), 1), "why_not": None}


def saving(job2: dict, before: dict | None, name: str, baseline: bool = False) -> dict:
    """Three ways, only between two jobs filled to the end with the AI there and every token counted."""
    ways = ("whole", "without_cv", "reading")

    def none(why: str) -> dict:
        return {way: {"percent": None, "why_not": why} for way in ways}
    if before is None:
        return none(NOT_PLANNED)
    for label, run in (("job 2", job2), (name, before)):
        if not run["to_the_end"]:
            return none(f"{label} was not filled to the end")
        if run["ai_lost"]:
            return none(f"{label}: the AI was not available")
        if run["outside_the_plan"]:
            return none(f"{label} is outside the plan: " + ", ".join(run["outside_the_plan"]))
        if run["tokens"]["at_least"]:
            return none(f"not every token of {label} is counted")
    mine, theirs = job2["tokens"], before["tokens"]
    found = {"whole": _percent(mine["sum"], theirs["sum"], name),
             "without_cv": _percent(mine["sum"] - mine["cv"], theirs["sum"] - theirs["cv"], name)}
    # The baseline reads and writes in one call: our reading alone against its whole would flatter us.
    found["reading"] = {"percent": None, "why_not": NO_SUCH_PART} if baseline \
        else {"percent": None, "why_not": "job 2 read a question inside its writing call"} if job2.get("picked") \
        else _percent(mine["reading"], theirs["reading"], name)
    return found


def cheaper_from(cv: float, first: float, second: float, theirs_first: float, theirs_second: float):
    """The smallest n with cv + first + (n - 1) x second <= the comparison's sum after n applications.

    "never" when our second costs as much as theirs or more, whatever the first one did (experiments.md E13).
    """
    if second >= theirs_second:
        return "never"
    behind = cv + first - theirs_first  # after application 1
    return 1 if behind <= 0 else math.ceil(behind / (theirs_second - second) - 1e-9) + 1


def break_even(one: dict, two: dict, theirs_first: dict | None, theirs: dict | None, cv_whole: bool) -> dict:
    """The two running sums after application 1 and 2, and from which application on we are cheaper."""
    why = NOT_PLANNED if theirs is None else None if cv_whole else \
        "no --cv-log holds a good reply of each of " + ", ".join(CV_PURPOSES) + ": C is not whole"
    named = [("job 1", one), ("job 2", two), ("baseline 2", theirs), ("baseline 1", theirs_first)]
    for label, run in named:
        if why or run is None:
            continue
        if not run["to_the_end"]:
            why = f"{label} was not filled to the end"
        elif run["ai_lost"]:
            why = f"{label}: the AI was not available"
        elif run["outside_the_plan"]:
            why = f"{label} is outside the plan: " + ", ".join(run["outside_the_plan"])
        elif run["tokens"]["at_least"]:
            why = f"not every token of {label} is counted"
    if why:
        return {"why_not": why}
    assumed = theirs_first is None  # not run: it would cost the portal another visit
    # Not the whole second run: a first job can be the simpler one, and a dearer opponent on it would flatter us.
    before = theirs["first_call"] if assumed else {"tokens": theirs_first["tokens"]["sum"],
                                                   "usd": theirs_first["list_cost_usd"]}
    if before is None:
        return {"why_not": "baseline 2 made no call that its first job could be assumed from"}
    out = {"why_not": None, "first_comparison": "assumed" if assumed else "measured"}
    cv = one["tokens"]["cv"] + two["tokens"]["cv"]
    money = [(run["list_cost_usd"], run["list_cost_cv_usd"]) for run in (one, two)]
    priced = all(None not in pair for pair in money) and None not in (before["usd"], theirs["list_cost_usd"])
    measures = {"tokens": (cv, one["tokens"]["sum"] - one["tokens"]["cv"], two["tokens"]["sum"] - two["tokens"]["cv"],
                           before["tokens"], theirs["tokens"]["sum"]),
                "usd": (money[0][1] + money[1][1], money[0][0] - money[0][1], money[1][0] - money[1][1],
                        before["usd"], theirs["list_cost_usd"]) if priced else None}
    for name, found in measures.items():
        if found is None:
            out[name] = None
            continue
        read, first, second, their_first, their_second = found
        start = cheaper_from(*found)
        out[name] = {"cv": read, "ours": [read + first, read + first + second],
                     "theirs": [their_first, their_first + their_second], "from": start,
                     # Two applications are run; beyond them it is arithmetic and said so.
                     "basis": "calculated" if start == "never" or start > 2 else
                     "assumed" if assumed else "measured",
                     "first_dearer": read + first > their_first}
    return out


def _running(members: list, measure: str) -> dict:
    """Both running sums, application by application, with our CV reading in them once."""
    ours = theirs = 0
    sums, read = [], None
    for found in members:
        even = found["break_even"][measure]
        if read is None and even["cv"]:
            read = even["cv"]  # once for the person, before application 1
            ours += read
        ours += even["ours"][0] - even["cv"]
        theirs += even["theirs"][0]
        sums.append([ours, theirs])
        ours += even["ours"][1] - even["ours"][0]
        theirs += even["theirs"][1] - even["theirs"][0]
        sums.append([ours, theirs])
    behind = [n for n, (mine, other) in enumerate(sums, 1) if mine > other]
    starts = [r["break_even"][measure]["from"] for r in members]
    never = starts.count("never")
    return {
        "applications": len(sums), "running_sums_ours_theirs": sums,
        # Still behind at the last one run: more applications than that were not looked at.
        "cheaper_from": None if not sums else f"not within the {len(sums)} applications run"
        if behind[-1:] == [len(sums)] else (behind or [0])[-1] + 1,
        "never": never, "from": {str(n): starts.count(n) for n in sorted({s for s in starts if s != "never"})},
        "said": f"cheaper from some application on in {len(starts) - never} of {len(starts)} pairs, never in {never}",
    }


def overall(rows: list) -> dict:
    """Per portal and over all pairs, in the order run; tokens and list price."""
    groups: dict = {}
    for found in sorted(rows, key=lambda r: str(r["sides"]["job1"]["started"])):
        for name in (str(found["system"]), "all"):
            groups.setdefault(name, []).append(found)
    out = {}
    for name, members in groups.items():
        counted = [r for r in members if not r["break_even"]["why_not"]]
        out[name] = _running(counted, "tokens") | {
            "usd": _running([r for r in counted if r["break_even"]["usd"]], "usd"), "pairs": len(members),
            "not_counted": [r["break_even"]["why_not"] for r in members if r["break_even"]["why_not"]],
            "comparison_on_first_jobs": dict(Counter(r["break_even"]["first_comparison"] for r in counted)),
            "basis": "applications 1 and 2 of each pair: ours measured, the comparison's as named above",
        }
    return out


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


def _sheets(sheet_dir: Path) -> tuple[list, list]:
    files = sorted(Path(sheet_dir).glob("*.json"))
    read = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    # SEAL.json lies beside the sheets and is none.
    return files, [s for s in read if "questions" in s]


def _inputs(paths: list) -> dict:
    """Every file a number came from: the logs and the worked-out values beside them."""
    beside = [p.with_suffix("") / "drafts.json" for p in paths]
    # Two CV logs can bear one name in different folders, so those are named with their folders.
    return {p.name if p.suffix == ".jsonl" and p.parent.name != "cv-runs"
            else f"{p.parent.parent.name}/{p.parent.name}/{p.name}": _file_hash(p)
            for p in paths + [b for b in beside if b.is_file()]}


def row(folder: Path, sheet_dir: Path, repeat: Path | None = None, baseline1: Path | None = None,
        baseline2: Path | None = None, kind: str | None = None, testers: dict | None = None,
        cv_log: list = ()) -> dict:
    folder = Path(folder)
    extra = {name: [Path(given)] for name, given in
             (("repeat", repeat), ("baseline1", baseline1), ("baseline2", baseline2)) if given}
    missing = [str(p) for paths in extra.values() for p in paths if not p.is_file()]
    if missing:
        raise Refused("no such log: " + ", ".join(missing))
    job1, job2 = applications(folder, {p.stem for paths in extra.values() for p in paths})
    logs = {"job1": job1, "job2": job2} | extra
    sheet_files, sheets = _sheets(sheet_dir)
    starts = {name: [_start(_read(p)) for p in paths] for name, paths in logs.items()}
    shas = {s.get("git_sha") for every in starts.values() for s in every}
    if len(shas) != 1 or shas & {None, "unknown"}:
        raise Refused("the runs are not all of one version: " + ", ".join(sorted(map(str, shas))))
    for name, of in (("repeat", "job2"), ("baseline1", "job1"), ("baseline2", "job2")):
        if name in logs and starts[name][0].get("url") != starts[of][0].get("url"):
            raise Refused(f"{name} is not a run of {of}")
    for name in logs:
        wanted = "baseline" if name.startswith("baseline") else "learn"
        others = {s.get("agent") for s in starts[name]} - {wanted}
        if others:
            raise Refused(f"{name} holds a run of another agent: {', '.join(sorted(map(str, others)))}")
    # The CV read when it was uploaded has a log of its own; it is part of what the first job cost.
    named = [q for p in map(Path, cv_log) for q in (sorted(p.glob("*.jsonl")) if p.is_dir() else [p])]
    missing = [str(p) for p in map(Path, cv_log) if not (p.is_file() or p.is_dir() and any(p.glob("*.jsonl")))]
    if missing:
        raise Refused("no CV log there: " + ", ".join(missing))
    # Each file once, however often it is named: a reading is paid once.
    cv_logs = list({q.resolve(): q for q in sorted((folder / "cv-runs").glob("*.jsonl")) + named}.values())
    cv_calls = [x for p in cv_logs for x in read_run(p)[0] if x.get("event") == "ai_call"]
    # C is whole where one folder of logs holds all three calls made from a CV, each answered.
    answered: dict = {}
    for p in cv_logs:
        answered.setdefault(p.resolve().parent, set()).update(
            x.get("purpose") for x in read_run(p)[0] if x.get("event") == "ai_call" and x.get("ok") is True)
    cv_whole = any(set(CV_PURPOSES) <= found for found in answered.values())
    if others := sorted({str(x.get("purpose")) for x in cv_calls} - set(CV_PURPOSES)):
        raise Refused("a CV log holds calls of another purpose: " + ", ".join(others))
    sides = {name: side(paths, sheets, name.startswith("baseline"), cv_calls if name == "job1" else (), testers)
             for name, paths in logs.items()}
    one, two = sides["job1"], sides["job2"]
    companies = [one["job"].get("company_name"), two["job"].get("company_name")]
    savings = {"against_job1": saving(two, one, "job 1"),
               "against_baseline2": saving(two, sides.get("baseline2"), "baseline 2", baseline=True)}
    main = savings["against_job1"]["without_cv"]["percent"]
    paid = "in these logs" if one["tokens"]["cv"] + two["tokens"]["cv"] else \
        "paid earlier, not in these logs" if (folder / "cv.lines.json").is_file() else "no CV was read"
    even = break_even(one, two, sides.get("baseline1"), sides.get("baseline2"), cv_whole)
    return {
        "break_even": even,
        "pair": kind_of([one["job"], two["job"]], kind), "system": one["job"].get("site_type"),
        "host": urlsplit(one["url"]).hostname, "companies": companies, "urls": [one["url"], two["url"]],
        "git_sha": shas.pop(), "cv_reading": paid,
        "sha256": {"profile": sorted({s.get("profile_sha256") for every in starts.values() for s in every} - {None}),
                   "sheets": {p.name: _file_hash(p) for p in sheet_files},
                   "logs": _inputs([p for paths in logs.values() for p in paths] + cv_logs)},
        "sides": {name: {k: v for k, v in run.items() if k != "job"} for name, run in sides.items()},
        "saving": savings | {"job2_calls": two["ai_calls"]},
        "goal_95": "not counted" if main is None else "yes" if main >= 95 else "no",
        "zero_calls": "yes" if two["ai_calls"] == 0 else "no",
        # 0 tokens with an empty box is not a success of learning: these stand apart.
        "zero_calls_nothing_empty": "yes" if two["ai_calls"] == 0 and not two["empty"] and two["to_the_end"]
        else "no",
    }


def one_job(path: Path, sheet_dir: Path, testers: dict | None = None) -> dict:
    """One run on its own (a first day, a link of its own): the same judge and the same count."""
    path = Path(path)
    if not path.is_file():
        raise Refused(f"no such log: {path}")
    sheet_files, sheets = _sheets(sheet_dir)
    baseline = _start(_read(path)).get("agent") == "baseline"
    found = side([path], sheets, baseline, testers=testers)
    return {k: v for k, v in found.items() if k != "job"} | {
        "sha256": {"sheets": {p.name: _file_hash(p) for p in sheet_files}, "logs": _inputs([path])}}


def _show_even(even: dict) -> str:
    if even["why_not"]:
        return "not counted: " + even["why_not"]
    said = []
    for name in ("tokens", "usd"):
        found = even[name]
        if found is None:
            said.append("list price ?")
            continue
        ours, theirs = ([f"{v:.4f}" if name == "usd" else str(v) for v in found[key]] for key in ("ours", "theirs"))
        when = "never" if found["from"] == "never" else f"from application {found['from']} on"
        said.append(f"{name} after applications 1, 2: ours {ours[0]}, {ours[1]} (measured) against {theirs[0]} "
                    f"({even['first_comparison']}), {theirs[1]}: cheaper {when} ({found['basis']})"
                    + (", the first is dearer" if found["first_dearer"] else ""))
    return "; ".join(said)


def _show(value) -> str:
    return "?" if value is None else str(value)


def cell(run: dict | None) -> str:
    """One job in one cell: the result, then the sum and its parts, then the boxes."""
    if run is None:
        return NOT_PLANNED
    used, how = run["tokens"], run["how"]
    parts = ", ".join(f"{name} {used[name]}" for name in PARTS if used[name])
    said = [run["result"], ("at least " if used["at_least"] else "") + f"{used['sum']} tok"
            + (f" ({parts})" if parts else ""), f"{run['ai_calls']} calls, {run['calls_failed']} failed",
            f"${_show(run['list_cost_usd'])}", f"{_show(run['seconds'])} s"]
    if how is None:
        given = run["given"] or {}
        said.append(f"how: not known, {run['steps']} steps, each with the CV ({_show(given.get('cv_chars'))} characters) "
                    f"and the job text ({_show(given.get('job_chars'))} characters)")
    else:
        said.append(f"proven {how['proven']}, worked out {how['worked out']} "
                    f"({how['worked out used again']} used again), saved {how['saved']}")
    if run["empty"]:
        said.append("empty: " + "; ".join(f"{e['label']} [{e['why']}]" for e in run["empty"]))
    if run["ai_lost"]:
        said.append("AI not available: " + ", ".join(run["ai_lost"]))
    said += run["outside_the_plan"]
    if run["repeated_without_ai"]:
        said.append(f"repeated once, {len(run['repeated_without_ai'])} run without the AI not counted")
    if run["not_on_sheet"]:
        said.append("not on the sheet: " + "; ".join(r["label"] for r in run["not_on_sheet"]))
    return ", ".join(said).replace("|", "/")


HEADER = ("pair", "system", "companies", "job 1", "job 2", "repeat", "baseline 1", "baseline 2",
          "saving vs job 1 %: without CV / whole / reading", "saving vs baseline 2 %: without CV / whole",
          "95 % goal", "zero calls", "zero calls, nothing empty", "cheaper than the comparison")


def table(found: dict) -> str:
    """The row under its column names."""
    return "\n".join(["| " + " | ".join(HEADER) + " |", "|" + "---|" * len(HEADER), line(found)])


def line(found: dict) -> str:
    cells = [_show(found["pair"]), _show(found["system"]), " / ".join(_show(c) for c in found["companies"])]
    cells += [cell(found["sides"].get(name)) for name in ("job1", "job2", "repeat", "baseline1", "baseline2")]
    for name, ways in (("against_job1", ("without_cv", "whole", "reading")),
                       ("against_baseline2", ("without_cv", "whole"))):
        cells.append(" / ".join(_show(found["saving"][name][way]["percent"]) for way in ways))
    cells += [found["goal_95"], found["zero_calls"], found["zero_calls_nothing_empty"],
              _show_even(found["break_even"])]
    return "| " + " | ".join(cells) + " |"


def _printed(path: Path) -> str:
    """A row as a shell saved it: Windows PowerShell writes UTF-16."""
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_row", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--one", type=Path, help="one run's log on its own")
    for name in ("repeat", "baseline1", "baseline2", "testers"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--sheets", type=Path)
    parser.add_argument("--all", type=Path, nargs="+", help="the printed rows of the pairs")
    parser.add_argument("--cv-log", type=Path, action="append", default=[])
    parser.add_argument("--kind", choices=("S1", "S2"), help="as the sealed list names this pair")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # redirected, Windows would use a code page that lacks most signs
        sys.stdout.reconfigure(encoding="utf-8")
    if args.all:
        # What a row printed ends with its JSON.
        rows = [json.loads(_printed(p).strip().splitlines()[-1]) for p in args.all]
        print(json.dumps(overall(rows)))
        return 0
    if (args.folder is None) == (args.one is None):
        parser.error("give the app's folder of a pair, or --one with a run's log")
    if args.sheets is None:
        parser.error("--sheets is needed")
    try:
        testers = json.loads(args.testers.read_text(encoding="utf-8")) if args.testers else None
        if args.one:
            found = one_job(args.one, args.sheets, testers)
            print(cell(found))
        else:
            found = row(args.folder, args.sheets, args.repeat, args.baseline1, args.baseline2, args.kind, testers,
                        args.cv_log)
            print(table(found))
    except Refused as why:
        print(f"refused: {why}")
        return 1
    print(json.dumps(found))  # ASCII: it survives whatever a shell does to it
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
