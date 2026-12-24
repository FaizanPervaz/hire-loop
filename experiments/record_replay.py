"""E6: record the first job's steps and replay them elsewhere. No AI call; Submit is never touched.

    python -m experiments.record_replay local                       everything on local copies
    python -m experiments.record_replay record URL --steps FILE --live     one load of a REAL page
    python -m experiments.record_replay replay URL --steps FILE --live     one load of a REAL page

Shows: what a recording of one job is worth on the same form and on other companies' forms. Needs:
experiments/data/forms (public question lists, saved once) and profiles/test.json. "local" loads nothing from
outside. "record" and "replay" fill a real page and are refused without --live; mind the limit on visits.

A replay is given every fair chance: the agent's own controls and fallbacks (id, name, exact label), a
step whose field is missing is skipped, and values that are the applicant's facts are slots of the profile.
"""

import argparse
import json
import re
import tempfile
import threading
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from experiments.common import ROOT, write_result
from experiments.local_form import _SCRIPT, _control_html
from hireloop import agent, cache, meanings, profile as profiles, success
from hireloop.browser import open_page
from hireloop.runlog import RunLog
from hireloop.types import Answer, Field, Locator, Meaning, Option

FORMS = ROOT / "experiments" / "data" / "forms"
PROFILE = ROOT / "profiles" / "test.json"
OTHERS = 4
_DECLINE = re.compile(r"(?:don.t|do not) (?:wish|want) to|decline to|prefer not to", re.I)
# "Right" is what the agent filled, read through by a person. These it filled wrongly: {question key: right answer}.
WRONG_BY_HAND = {"preferred last name": "Sample"}


class Nobody:
    """A person who answers nothing: every question the agent cannot settle stays open."""

    def ask(self, questions, *args, **kwargs):
        return [None] * len(questions)

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class Declines(Nobody):
    """The person at the recording: declines voluntary questions about themselves, answers nothing else."""

    def ask(self, questions, *args, **kwargs):
        return [next((o for o in q.field.options if _DECLINE.search(o.label)), None) for q in questions]


def fresh_cache(site_type: str, host: str) -> str:
    """An empty cache that knows one thing the agent learns on its first Greenhouse run: the phone country field."""
    directory = tempfile.mkdtemp()
    log = RunLog(tempfile.mkdtemp(), site="experiment", company="seed")
    snap = cache.load(directory, log, meanings.VERSION)
    snap.learn_site(site_type, {"recognise": {"hosts": [host], "markers": []},
                                "submit": agent.SUBMIT.get(site_type, agent.ANY_SUBMIT),
                                "standard": {"country": asdict(Meaning("country_of_residence"))}})
    snap.save("seed", log)
    return directory


class Recorder(agent.Run):
    """The agent, noting each field it fills. The notes are the recording."""

    steps: list = []
    last = None

    def open(self):
        Recorder.last, found = self, super().open()
        self.opened = found[0]
        return found

    def fill(self, field, answer, option):
        done = super().fill(field, answer, option)
        if done[0]:
            slot = next((n for n, v in self.profile.facts.items() if v == answer.text), None) if option is None else None
            Recorder.steps.append({
                "key": field.key, "label": field.label, "control": field.control,
                "locators": [asdict(at) for at in field.locators], "slot": slot,
                "value": None if slot else option.label if option else answer.text})
        return done


def by_agent(page, url: str, cache_dir, runs, person=None) -> tuple[dict, list]:
    """One run of the real agent without AI, by default with nobody answering, and what it filled."""
    Recorder.steps, original = [], agent.Run
    agent.Run = Recorder
    try:
        end = agent.run(page, url, cache_dir=cache_dir, profile_path=PROFILE, runs_dir=runs, no_ai=True,
                        person=person or Nobody())
    finally:
        agent.Run = original
    return end, list(Recorder.steps)


def replay(page, url: str, steps: list, runs) -> dict:
    """Play the recording on another page. Every step is logged; the page is judged as in a real run."""
    profile = profiles.load(PROFILE)
    log = RunLog(runs, site="experiment", company="record-replay")
    log.write("run_start", agent="experiment", experiment="record_replay", url=url)
    run = agent.Run(page, url, cache.load(tempfile.mkdtemp(), log, meanings.VERSION), profile, PROFILE, log, True)
    job, _ = run.open()
    run.controls.submit_locators = agent.SUBMIT.get(job.site_type, agent.ANY_SUBMIT)
    done = []
    for number, step in enumerate(steps):
        text = profile.facts[step["slot"]] if step["slot"] else step["value"]
        field = Field(key=step["key"], label=step["label"], control=step["control"], required=True,
                      locators=tuple(Locator(**at) for at in step["locators"]))
        try:
            field = replace(field, options=(Option(text),))
            ok, _, _, actual = run.fill(field, Answer(text, text), Option(text))
            error = None
        except Exception as failure:  # the field or the option is not there: skipped
            ok, actual, error = False, None, type(failure).__name__
        done.append({"step": number, "label": step["label"], "ok": ok, "error": error})
        run.step("fill", step["key"], "replay", ok=ok, detail={"expected": text, "actual": actual, "error": error})
    # In its favour: every field on the page counts as read, though a recording knows only its own.
    judged = success.evaluate(run.controls, run.controls.submit_locators, [d["ok"] for d in done if d["ok"]], run.frame,
                              read=[field.label for field in run.read(job)])
    log.end(outcome="ready" if judged["ok"] else "failed", success=judged)
    return {"run_id": log.run_id, "completed": judged["ok"], "steps": done, "run": run, "job": job}


def held(run, job) -> dict:
    """What every required field on the page holds now: {(key, occurrence): (label, value)}."""
    found = {}
    for field in run.read(job):
        if not field.required:
            continue
        try:
            value = run.controls.read(field.control, run.spec(field), run.frame)
        except Exception:
            value = None
        found[(field.key, field.occurrence)] = (field.label, value)
    return found


def tally(page_holds: dict, filled: dict) -> dict:
    """Required fields right, wrong and empty. ``filled`` is what the agent put there: rules and profile facts."""
    out = {"required": len(page_holds), "right": 0, "wrong": [], "empty": [], "not_judged": []}
    for at, (label, value) in page_holds.items():
        if value in (None, "", [], False):
            out["empty"].append(label)
        elif at[0] in WRONG_BY_HAND and value != WRONG_BY_HAND[at[0]]:
            out["wrong"].append([label, value, WRONG_BY_HAND[at[0]]])
        elif at not in filled:
            out["not_judged"].append([label, value])  # the replay filled what the agent leaves open
        elif filled[at] == value:
            out["right"] += 1
        else:
            out["wrong"].append([label, value, filled[at]])
    return out


def with_help(field: dict) -> str:
    """The control of the shared local form, with the question's help line tied to it as on the live page."""
    html = _control_html(field)
    if not field.get("help"):
        return html
    ident = escape(field["id"])
    html = re.sub(rf'(<(?:input|textarea)[^>]*? id="{re.escape(ident)}"|<(?:input|textarea) id="{re.escape(ident)}")',
                  rf'\1 aria-describedby="{ident}-description"', html, count=1)
    return f'{html}<div id="{ident}-description">{escape(field["help"])}</div>'


def serve(form: dict) -> ThreadingHTTPServer:
    """A local copy of one form. Nothing is accepted by POST."""
    body = (f'<!doctype html><meta charset="utf-8"><title>Job Application for {escape(form["title"])} at '
            f'{escape(form["company"])}</title><h1>LOCAL COPY (not the live site)</h1>'
            f'<div class="job__location">{escape(form["location"])}</div><form id="application-form" method="post">'
            f'{"".join(map(with_help, form["fields"]))}<button type="submit">Submit application</button></form>'
            f"<script>{_SCRIPT}</script>").encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def on_copy(name: str, work) -> object:
    """Do ``work(page, url)`` on the local copy of one company's form, in a fresh browser."""
    server = serve(json.loads((FORMS / f"{name}.json").read_text(encoding="utf-8")))
    try:
        with open_page() as page:
            return work(page, f"http://127.0.0.1:{server.server_port}/{name}")
    finally:
        server.shutdown()
        server.server_close()


def agent_on(name: str, cache_dir, runs, person=None) -> dict:
    """The agent on one copy: outcome, what each required field holds, and its steps."""
    def work(page, url):
        end, steps = by_agent(page, url, cache_dir, runs, person)
        return end, steps, held(Recorder.last, Recorder.last.opened)
    end, steps, holds = on_copy(name, work)
    return {"completed": end["outcome"] == "ready", "outcome": end["outcome"], "tokens": end["total_tokens"],
            "steps": steps, "holds": holds}


def compare(name: str, steps: list, cache_dir, runs) -> dict:
    """Agent and replay on copies of the same form."""
    ours = agent_on(name, cache_dir, runs)
    truth = {at: value for at, (_, value) in ours["holds"].items() if value not in (None, "", [], False)}

    def work(page, url):
        result = replay(page, url, steps, runs)
        return result, held(result["run"], result["job"])
    result, holds = on_copy(name, work)
    return {"company": name, "agent": {"completed": ours["completed"], "outcome": ours["outcome"], "tokens": ours["tokens"],
                                       **tally(ours["holds"], truth)},
            "replay": {"completed": result["completed"], "tokens": 0, "steps_done": sum(s["ok"] for s in result["steps"]),
                       "steps": len(steps), **tally(holds, truth)}}


def local(args) -> dict:
    """Record at the first form that needs no more than declining, then the next four, then all others."""
    names = sorted(p.stem for p in FORMS.glob("*.json"))
    for first in names:
        cache_dir = fresh_cache("127.0.0.1", "127.0.0.1")
        recorded = agent_on(first, cache_dir, args.runs, Declines())
        if recorded["completed"]:
            break
    else:
        raise SystemExit("no form can be completed without AI: nothing to record")
    at = names.index(first)
    rest = names[at + 1:] + names[:at]
    steps, result = recorded["steps"], {"recorded_at": first, "recording": recorded["steps"]}
    with ProcessPoolExecutor(4) as pool:  # one browser each
        jobs = [pool.submit(compare, name, steps, cache_dir, args.runs) for name in [first, *rest[:args.limit]]]
        rows = [job.result() for job in jobs]
    result["same_job"] = rows[0]
    result["others"] = [row | {"among_the_four": n < OTHERS} for n, row in enumerate(rows[1:])]
    return result


def show(result: dict) -> None:
    """One line per form."""
    print("recorded at", result["recorded_at"], "with", len(result["recording"]), "steps")
    for row in [result["same_job"], *result["others"]]:
        line = [f"{who} {'COMPLETED' if row[who]['completed'] else 'open     '} right {row[who]['right']:2} of "
                f"{row[who]['required']:2} wrong {len(row[who]['wrong'])} unjudged {len(row[who]['not_judged'])}"
                for who in ("agent", "replay")]
        print(f"{row['company']:12} {'*' if row.get('among_the_four') else ' '} {line[0]} | {line[1]}")


def main(argv: list[str] | None = None) -> None:
    """Run one of the three commands."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["local", "record", "replay"])
    parser.add_argument("url", nargs="?")
    parser.add_argument("--steps", type=Path)
    parser.add_argument("--live", action="store_true", help="yes, load a real page")
    parser.add_argument("--limit", type=int, default=99)
    parser.add_argument("--runs", type=Path, default=ROOT / "runs" / "experiments")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence" / "experiments")
    args = parser.parse_args(argv)
    if args.step != "local" and not args.live:
        parser.error(f"{args.step} loads a real company's page: say --live if you mean it")
    if args.step == "local":
        result = local(args)
        show(result)
        print(write_result(args.out, "record_replay_local", sorted(FORMS.glob("*.json")) + [PROFILE], result))
        return
    with open_page() as page:
        if args.step == "record":
            end, steps = by_agent(page, args.url, fresh_cache("greenhouse", "boards.greenhouse.io"), args.runs)
            args.steps.write_text(json.dumps({"url": args.url, "outcome": end["outcome"], "steps": steps}, indent=1), encoding="utf-8")
            print(end["run_id"], end["outcome"], len(steps), "steps")
            return
        found = replay(page, args.url, json.loads(args.steps.read_text(encoding="utf-8"))["steps"], args.runs)
        holds = held(found["run"], found["job"])
        page.screenshot(path=args.runs / f"{found['run_id']}.png", full_page=True)
    result = {"url": args.url, "run_id": found["run_id"], "completed": found["completed"], "steps": found["steps"],
              "required": len(holds), "holds": [[label, value] for label, value in holds.values()]}
    print(json.dumps(result, indent=1, ensure_ascii=True))
    print(write_result(args.out, "record_replay_live", [args.steps, PROFILE], result))


if __name__ == "__main__":
    main()
