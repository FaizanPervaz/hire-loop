"""Command line of spec section 6.

Each subcommand imports its module only when it runs and calls that module's
``command(args) -> int``, which returns the exit code. ``run`` is served by
``hireloop.agent``; the others by the module of the same name.
"""

import argparse
import importlib
import signal
import sys
from pathlib import Path

EXIT_READY, EXIT_FAILED, EXIT_NEEDS_PERSON, EXIT_USAGE = 0, 1, 2, 3

_MODULES = {"app": "app.server", "run": "agent", "baseline": "baseline", "report": "report", "cache": "cache"}


class _Parser(argparse.ArgumentParser):
    """An ArgumentParser that exits with the bad-usage code of the spec."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    """Return the parser for every subcommand and option of spec section 6."""
    parser = _Parser(prog="hireloop")
    commands = parser.add_subparsers(dest="command", required=True)

    app = commands.add_parser("app", help="the local web app: your CV, your details, job links")
    app.add_argument("--home", metavar="DIR", help="the private folder; default is in your user data")
    app.add_argument("--port", type=int, default=0)
    app.add_argument("--person", dest="person_id", metavar="ID", help="whose details; without it the screen asks")
    app.add_argument("--test-person", action="store_true", help="a made-up applicant, for testing")
    app.add_argument("--no-browser", action="store_true")

    run = commands.add_parser("run", help="fill one application, learning as it goes")
    run.add_argument("url")
    run.add_argument("--ask", action="store_true", help="the app can answer: wait for the person at a wall")
    run.add_argument("--cache", default="cache", metavar="DIR")
    run.add_argument("--no-ai", action="store_true", help="any need for AI fails the run")
    run.add_argument("--home", metavar="DIR", help="private folder with profile.json, cache and runs")
    run.add_argument("--person", dest="person_id", metavar="ID", help="whose folder under --home, when it holds several people")
    run.add_argument("--lent", action="store_true", help="the app lent this application answers of its own")
    run.add_argument("--allow-host", action="append", default=[], metavar="HOST",
                     help="another site the form may be on, after the person agreed (repeatable)")
    run.add_argument("--no-rules", action="store_true",
                     help="experiments only: no hand-written wording rules; legal and consent rules stay")
    run.add_argument("--assist", action="store_true",
                     help="show the browser, ask you what it cannot answer, leave the form open")

    baseline = commands.add_parser("baseline", help="AI on every step, no cache")
    baseline.add_argument("url")
    baseline.add_argument("--home", metavar="DIR", help="private folder with profile.json and runs")
    baseline.add_argument("--person", dest="person_id", metavar="ID", help="whose folder under --home, when it holds several people")
    baseline.add_argument("--lent", action="store_true", help="the app lent this application answers of its own")

    for command in (run, baseline):
        command.add_argument("--answers", metavar="FILE", help="experiments only: an invented person's prepared answers")
        command.add_argument("--profile", default="profiles/test.json", metavar="FILE")
        command.add_argument("--headed", action="store_true")
        command.add_argument("--runs", default="runs", metavar="DIR")

    report = commands.add_parser("report", help="table from raw logs")
    report.add_argument("runs", metavar="DIR")

    cache = commands.add_parser("cache", help="show or roll back learned data")
    actions = cache.add_subparsers(dest="action", required=True)
    show = actions.add_parser("show")
    rollback = actions.add_parser("rollback")
    rollback.add_argument("version", type=int)
    for action in (show, rollback):
        action.add_argument("--cache", default="cache", metavar="DIR")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    # Page wording goes to the terminal. Piped on Windows that is cp1252, and printing must never end a run.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.command == "run" and getattr(args, "home", None) and hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)  # the app's Stop ends the run cleanly
    name = f"hireloop.{_MODULES[args.command]}"
    try:
        module = importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name != name:
            raise
        print(f"hireloop: '{args.command}' is not built yet", file=sys.stderr)
        return EXIT_FAILED
    from hireloop.person import Person, at_terminal

    if args.command in ("run", "baseline") and getattr(args, "person_id", None) and not args.home:
        print("hireloop: --person needs --home, the folder that holds the people", file=sys.stderr)
        return EXIT_USAGE
    if args.command in ("run", "baseline") and getattr(args, "home", None):
        home = Path(args.home).resolve()
        if any((folder / ".git").exists() for folder in (home, *home.parents)) or "onedrive" in str(home).casefold():
            print("hireloop: --home must be a private folder, outside git and OneDrive", file=sys.stderr)
            return EXIT_USAGE
        from hireloop import people

        ident = getattr(args, "person_id", None)
        if ident or people.is_root(home):  # never "the first one": the person is named or nothing runs
            try:
                args.shared = str(home / people.SHARED)
                home = people.folder(home, ident)
            except people.PeopleError as error:
                print(f"hireloop: {error} Name the person with --person.", file=sys.stderr)
                return EXIT_USAGE
        args.profile, args.cache, args.runs = str(home / "profile.json"), str(home / "cache"), str(home / "runs")
    if getattr(args, "assist", False) and at_terminal(sys.stdin):  # nobody to ask without a terminal
        args.person = Person(args.profile)  # after --home: the saved answers stand beside that profile
    return module.command(args)
