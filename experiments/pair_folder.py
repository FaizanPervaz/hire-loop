"""The folder one pair is run in (experiments/COUNTED_RUNS.md).

    python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --cv-lines cv.lines.json --sheets S1.json S2.json
    python -m experiments.pair_folder DIR --repeat        after job 2: the copy the --no-ai repeat runs in
    python -m experiments.pair_folder DIR --check --links URL1 URL2 --cv-log DIR0/cv-runs --cv-log LIST/cv-runs
                                                          before every run that loads a page
"""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from hireloop import cvlines, prepared, profile as profiles
from hireloop.baseline import Baseline, usable_lines
from hireloop.controls import ControlError
from hireloop.runlog import read_run


def make(folder: Path, profile: Path, cv: Path, cv_lines: Path, sheets: list) -> None:
    """``profile`` as the app saved it: no answers for a job. ``cv_lines`` made once from ``cv`` by
    ``experiments.cv_lines``: the same in every pair, else one pair would write from a CV and another not."""
    prepared.invented_only(profile)
    app = folder / "app"
    app.mkdir(parents=True)  # never over an earlier pair
    (folder / "sheets").mkdir()
    shutil.copy(cv, app / "cv.pdf")
    shutil.copy(cv_lines, app / cvlines.FILE)
    if not cvlines.stored(app):
        raise SystemExit("pair_folder: these CV lines were not made from this CV")
    person = json.loads(profile.read_text(encoding="utf-8"))
    person["facts"]["resume"] = str((app / "cv.pdf").resolve())
    (app / "profile.json").write_text(json.dumps(person, ensure_ascii=False, indent=1), encoding="utf-8")
    for sheet in sheets:
        shutil.copy(sheet, folder / "sheets" / Path(sheet).name)


def repeat(folder: Path) -> None:
    """What the applications left (profile, CV, what was learned), without their runs and record."""
    shutil.copytree(folder / "app", folder / "repeat",
                    ignore=shutil.ignore_patterns("runs", "cv-runs", "hireloop.db*", "last-run.txt"))
    # The copy still names the first folder's CV, and a run may only upload the CV of its own folder.
    path = folder / "repeat" / "profile.json"
    person = json.loads(path.read_text(encoding="utf-8"))
    person["facts"]["resume"] = str((folder / "repeat" / "cv.pdf").resolve())
    path.write_text(json.dumps(person, ensure_ascii=False, indent=1), encoding="utf-8")


def check(folder: Path) -> list[str]:
    """Before a run that costs a page load: what in this folder would spoil it for one side. Returns the folders
    looked at; stops with the fault."""
    homes = [name for name in ("app", "repeat") if (folder / name).is_dir()]
    if "app" not in homes:
        raise SystemExit(f"pair_folder: {folder} is no pair folder")
    for name in homes:
        home = folder / name
        if not (home / "cv.pdf").is_file():
            raise SystemExit(f"pair_folder: {name}: no cv.pdf")
        if not usable_lines(home):
            raise SystemExit(f"pair_folder: {name}: no usable CV lines made from its cv.pdf")
        path = home / "profile.json"
        try:  # the product's own guard, as both agents meet it at a file box
            prepared.invented_only(path)
            one = Baseline(None, "", profiles.load(path), path, None)
            one.own_file(str(one.profile.facts.get("resume") or ""))  # what the comparison sends
            if one.app_cv() != (home / "cv.pdf").resolve():  # what ours sends
                raise ControlError("our agent would not take this folder's cv.pdf")
        except (ControlError, OSError, ValueError) as why:
            raise SystemExit(f"pair_folder: {name}: the CV could not be uploaded from here: {why}") from why
    people = [json.loads((folder / name / "profile.json").read_text(encoding="utf-8")) for name in homes]
    for person in people:
        person["facts"].pop("resume", None)  # each folder names its own
    if any(person != people[0] for person in people[1:]):
        raise SystemExit("pair_folder: app and repeat: the profile is not the same")
    return homes


ROOT = Path(__file__).resolve().parents[1]


def uncommitted() -> str:
    """What of the program and the run scripts is not in the commit the rows will name."""
    found = subprocess.run(["git", "status", "--porcelain", "--", "hireloop", "experiments"], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
    if found.returncode:
        raise SystemExit("pair_folder: the commit of these runs cannot be told")
    return found.stdout.strip()


def preflight(folder: Path, links: list, cv_logs: list) -> list[str]:
    """Everything that can be seen to be wrong before a load is spent."""
    if not links:
        raise SystemExit("pair_folder: --check needs --links, the links of the jobs")
    if len(cv_logs) != 2:
        raise SystemExit("pair_folder: --check needs --cv-log twice: the CV's lines and its upload")
    if any((above / ".git").exists() for above in (folder, *folder.parents)):
        raise SystemExit(f"pair_folder: {folder} lies in a git folder, which the app refuses")
    if found := uncommitted():
        raise SystemExit(f"pair_folder: uncommitted changes: {found}")
    homes = check(folder)
    sheets = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "sheets").glob("*.json"))]
    for link in links:
        if not any(sheet.get("url") == link for sheet in sheets):
            raise SystemExit(f"pair_folder: no sheet for {link}")
    seen: set = set()
    for given in cv_logs:
        files = sorted(given.glob("*.jsonl")) if given.is_dir() else [given] if given.is_file() else []
        if seen & {p.resolve() for p in files}:
            raise SystemExit(f"pair_folder: --check needs two different CV logs, {given} is named twice")
        seen |= {p.resolve() for p in files}
        calls = [x for p in files for x in read_run(p)[0] if x.get("event") == "ai_call"]
        if not any(x.get("purpose") == "cv" and x.get("ok") is True for x in calls):
            raise SystemExit(f"pair_folder: no CV reading in {given}")
    return homes


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_folder", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--links", nargs="+", default=[])
    parser.add_argument("--cv-log", type=Path, action="append", default=[])
    for name in ("profile", "cv", "cv-lines"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--sheets", nargs="+", type=Path, default=[])
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    if args.check:
        print("checked: " + ", ".join(preflight(folder, args.links, args.cv_log)))
        return 0
    if args.repeat:
        repeat(folder)
        check(folder)
        print(f"next: python -m hireloop run URL_OF_JOB_2 --home {folder / 'repeat'} --no-ai")
        return 0
    if not (args.profile and args.cv and args.cv_lines and args.sheets):
        parser.error("--profile, --cv, --cv-lines and --sheets are needed")
    make(folder, args.profile, args.cv, args.cv_lines, args.sheets)
    check(folder)
    print(f"next: python -m hireloop app --test-person --home {folder / 'app'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
