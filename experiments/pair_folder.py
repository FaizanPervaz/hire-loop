"""The folder one pair is run in (experiments/COUNTED_RUNS.md).

    python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf [--cv-lines cv.lines.json] --sheets S1.json S2.json
    python -m experiments.pair_folder DIR --repeat        after job 2: the copy the --no-ai repeat runs in
"""

import argparse
import json
import shutil
from pathlib import Path

from hireloop import cvlines, prepared


def make(folder: Path, profile: Path, cv: Path, cv_lines: Path | None, sheets: list) -> None:
    """``profile`` as the app saved it: no answers for a job. ``cv_lines`` as the app made them from ``cv``, if it
    did: it makes them in the first run that needs the CV, so without them that run pays for them."""
    prepared.invented_only(profile)
    app = folder / "app"
    app.mkdir(parents=True)  # never over an earlier pair
    (folder / "sheets").mkdir()
    shutil.copy(cv, app / "cv.pdf")
    if cv_lines:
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


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_folder", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeat", action="store_true")
    for name in ("profile", "cv", "cv-lines"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--sheets", nargs="+", type=Path, default=[])
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    if args.repeat:
        repeat(folder)
        print(f"next: python -m hireloop run URL_OF_JOB_2 --home {folder / 'repeat'} --no-ai")
        return 0
    if not (args.profile and args.cv and args.sheets):
        parser.error("--profile, --cv and --sheets are needed")
    make(folder, args.profile, args.cv, args.cv_lines, args.sheets)
    if not args.cv_lines:
        print("no CV lines given: the first run that needs the CV makes them and pays for it; name that price")
    print(f"next: python -m hireloop app --test-person --home {folder / 'app'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
