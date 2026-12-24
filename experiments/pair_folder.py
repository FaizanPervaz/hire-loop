"""The folder one pair is run in (experiments/COUNTED_RUNS.md).

    python -m experiments.pair_folder DIR --list LIST --sheets S1.json S2.json
    python -m experiments.pair_folder DIR --repeat        after job 2: the copy the --no-ai repeat runs in
    python -m experiments.pair_folder DIR --check --links URL1 URL2 --cv-log LIST/cv-runs
                                                          before every run that loads a page
"""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from hireloop import cvlines, prepared, profile as profiles
from hireloop.baseline import Baseline, usable_lines
from hireloop.controls import ControlError
from hireloop.runlog import read_run


# What the app made when the list was filled: a pair gets all of it, and nothing is made a second time.
OF_THE_LIST = ("profile.json", "cv.pdf", cvlines.FILE, "cv.sentences.json")
SEALED = ("profile.json", cvlines.FILE, "cv.sentences.json")
CHANGED = "cv.sentences.yours.json"  # a sentence changed or struck is a statement the comparison would not have


def sentences_of(folder: Path, name: str) -> None:
    """At least one sentence made from this CV, and none changed or struck by the person."""
    mine = folder / CHANGED
    if mine.is_file() and any(json.loads(mine.read_text(encoding="utf-8")).values()):
        raise SystemExit(f"pair_folder: {name}: a sentence was changed or struck out; the counted runs take them as made")
    try:
        made = json.loads((folder / "cv.sentences.json").read_text(encoding="utf-8"))
        current = made["sha256"] == hashlib.sha256((folder / "cv.pdf").read_bytes()).hexdigest()
        usable = current and any(str(x.get("text") or "").strip() for x in made["sentences"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        usable = False
    if not usable:
        raise SystemExit(f"pair_folder: {name}: no usable sentence made from its cv.pdf")


def make(folder: Path, listed: Path, sheets: list) -> None:
    """``listed``: the folder in which the list was filled in the app. No answers for a job."""
    if missing := [name for name in OF_THE_LIST if not (listed / name).is_file()]:
        raise SystemExit(f"pair_folder: {listed} has no {', '.join(missing)}")
    prepared.invented_only(listed / "profile.json")
    if not cvlines.stored(listed):
        raise SystemExit("pair_folder: the CV lines there were not made from the CV there")
    sentences_of(listed, str(listed))
    app = folder / "app"
    app.mkdir(parents=True)  # never over an earlier pair
    (folder / "sheets").mkdir()
    for name in OF_THE_LIST:
        shutil.copy(listed / name, app / name)
    person = json.loads((app / "profile.json").read_text(encoding="utf-8"))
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
        sentences_of(home, name)
        path = home / "profile.json"
        try:  # the product's own guard, as both agents meet it at a file box
            prepared.invented_only(path)
            one = Baseline(None, "", profiles.load(path), path, None)
            one.own_file(str(one.profile.facts.get("resume") or ""))  # what the comparison sends
            if one.app_cv() != (home / "cv.pdf").resolve():  # what ours sends
                raise ControlError("our agent would not take this folder's cv.pdf")
        except (ControlError, OSError, ValueError) as why:
            raise SystemExit(f"pair_folder: {name}: the CV could not be uploaded from here: {why}") from why
    for file in (cvlines.FILE, "cv.sentences.json"):
        if len({(folder / name / file).read_bytes() for name in homes}) > 1:
            raise SystemExit(f"pair_folder: app and repeat: {file} is not the same")
    people = [json.loads((folder / name / "profile.json").read_text(encoding="utf-8")) for name in homes]
    for person in people:
        person["facts"].pop("resume", None)  # each folder names its own
    if any(person != people[0] for person in people[1:]):
        raise SystemExit("pair_folder: app and repeat: the profile is not the same")
    return homes


ROOT = Path(__file__).resolve().parents[1]
UPLOAD_CALLS = {"cv": "CV reading", "cv_lines": "reading of the CV lines", "cv_check": "check of the sentences"}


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
    if len(cv_logs) != 1:
        raise SystemExit("pair_folder: --check needs --cv-log once: LIST/cv-runs, the upload")
    if any((above / ".git").exists() for above in (folder, *folder.parents)):
        raise SystemExit(f"pair_folder: {folder} lies in a git folder, which the app refuses")
    if found := uncommitted():
        raise SystemExit(f"pair_folder: uncommitted changes: {found}")
    homes = check(folder)
    sheets = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "sheets").glob("*.json"))]
    for link in links:
        if not any(sheet.get("url") == link for sheet in sheets):
            raise SystemExit(f"pair_folder: no sheet for {link}")
    given = cv_logs[0]
    files = sorted(given.glob("*.jsonl")) if given.is_dir() else [given] if given.is_file() else []
    calls = [x for p in files for x in read_run(p)[0] if x.get("event") == "ai_call"]
    for kind, what in UPLOAD_CALLS.items():  # each with a good reply, or the price of the CV is not whole
        if not any(x.get("purpose") == kind and x.get("ok") is True for x in calls):
            raise SystemExit(f"pair_folder: no {what} ({kind}) in {given}")
    return homes


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_folder", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--links", nargs="+", default=[])
    parser.add_argument("--cv-log", type=Path, action="append", default=[])
    parser.add_argument("--list", type=Path, dest="listed")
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
    if not (args.listed and args.sheets):
        parser.error("--list and --sheets are needed")
    make(folder, args.listed.resolve(), args.sheets)
    check(folder)
    for name in SEALED:  # to set beside the seals in the plan
        print(f"sha256 {hashlib.sha256((args.listed.resolve() / name).read_bytes()).hexdigest()}  {name}")
    print(f"next: python -m hireloop app --test-person --home {folder / 'app'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
