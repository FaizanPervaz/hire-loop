"""The folder one pair is run in (experiments/COUNTED_RUNS.md).

    python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --answers A.json --sheets S1.json S2.json
    python -m experiments.pair_folder DIR --repeat        after job 2: the copy the --no-ai repeat runs in
"""

import argparse
import json
import shutil
from pathlib import Path

from hireloop import people, prepared


def make(folder: Path, profile: Path, cv: Path, answers: Path, sheets: list) -> None:
    prepared.invented_only(profile)
    prepared.load(answers)
    root = folder / "app"
    root.mkdir(parents=True)  # never over an earlier pair; an empty root also has nothing shared
    ident = people.add(root, "pair")["id"]
    app = people.folder(root, ident)
    (folder / "sheets").mkdir()
    shutil.copy(cv, app / "cv.pdf")
    person = json.loads(profile.read_text(encoding="utf-8"))
    person["id"] = ident
    person["facts"]["resume"] = str((app / "cv.pdf").resolve())
    (app / "profile.json").write_text(json.dumps(person, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy(answers, folder / "answers.json")
    for sheet in sheets:
        shutil.copy(sheet, folder / "sheets" / Path(sheet).name)


def person_folder(folder: Path) -> Path:
    """The folder of the pair's one person."""
    [person] = people.load(folder / "app")
    return people.folder(folder / "app", person["id"])


def repeat(folder: Path) -> None:
    """What the applications left (profile, CV, what was learned), without their runs and record."""
    shutil.copytree(person_folder(folder), folder / "repeat",
                    ignore=shutil.ignore_patterns("runs", "cv-runs", "hireloop.db*", "last-run.txt"))


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pair_folder", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeat", action="store_true")
    for name in ("profile", "cv", "answers"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--sheets", nargs="+", type=Path, default=[])
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    if args.repeat:
        repeat(folder)
        print(f"next: python -m hireloop run URL_OF_JOB_2 --home {folder / 'repeat'} "
              f"--answers {folder / 'answers.json'} --lent --no-ai")
        return 0
    if not (args.profile and args.cv and args.answers and args.sheets):
        parser.error("--profile, --cv, --answers and --sheets are needed")
    make(folder, args.profile, args.cv, args.answers, args.sheets)
    print(f"next: python -m hireloop app --test-person --home {folder / 'app'} --person {person_folder(folder).name}")
    print(f"the pair row reads {person_folder(folder)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
