"""The CV lines of the counted runs, made once per CV before the pairs (experiments/COUNTED_RUNS.md).

    python -m experiments.cv_lines DIR --cv CV.pdf --profile P.json

The app's own function makes them, in a folder of their own, with the raw log beside them. The same
``cv.lines.json`` then goes into every pair, for both agents. No pair pays for it; the sum does.
"""

import argparse
import hashlib
import shutil
from pathlib import Path

from hireloop import cvlines, prepared
from hireloop.runlog import RunLog, totals


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cv_lines", description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--cv", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    prepared.invented_only(args.profile)
    if folder.exists():
        raise SystemExit("cv_lines: the folder is there already; sealed lines are never made again over it")
    folder.mkdir(parents=True)
    shutil.copy(args.cv, folder / "cv.pdf")
    shutil.copy(args.profile, folder / "profile.json")  # its name and contact are taken out of what is sent
    log = RunLog(folder / "cv-runs", site="cv", company="cv")
    if not cvlines.lines(folder, log):
        raise SystemExit("cv_lines: no lines were made from this CV")
    used = totals(log.lines)
    print(f"{used['total_tokens']}{'' if used['tokens_known'] else ' at least'} tokens, "
          f"list price {used.get('list_cost_usd')} USD, {used['ai_calls']} AI call(s)")
    print(f"sha256 {hashlib.sha256((folder / cvlines.FILE).read_bytes()).hexdigest()}  {folder / cvlines.FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
