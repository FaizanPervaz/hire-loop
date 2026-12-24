"""The folder one pair is run in (experiments/COUNTED_RUNS.md).

    python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --cv-lines cv.lines.json --sheets S1.json S2.json
    python -m experiments.pair_folder DIR --repeat        after job 2: the copy the --no-ai repeat runs in
    python -m experiments.pair_folder DIR --check         before a run that loads a page
"""

import argparse
import json
import shutil
from pathlib import Path

from hireloop import cvlines, prepared, profile as profiles
from hireloop.baseline import Baseline
from hireloop.controls import ControlError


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
        if not cvlines.stored(home):
            raise SystemExit(f"pair_folder: {name}: no CV lines made from its cv.pdf")
        path = home / "profile.json"
        try:  # the product's own guard, as both agents meet it at a file box
            one = Baseline(None, "", profiles.load(path), path, None)
            one.own_file(str(one.profile.facts.get("resume") or ""))
        except (ControlError, OSError, ValueError) as why:
            raise SystemExit(f"pair_folder: {name}: the CV could not be uploaded from here: {why}") from why
    return homes


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_folder", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--check", action="store_true")
    for name in ("profile", "cv", "cv-lines"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--sheets", nargs="+", type=Path, default=[])
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    if args.check:
        print("checked: " + ", ".join(check(folder)))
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
