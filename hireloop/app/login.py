"""Which Claude login the app uses, and which account that is. No AI call: `claude auth status` costs nothing.

A login folder is one under ``~/.ccs/instances``; only its name is kept, in the person's data folder. The
account's e-mail is for the screen alone: it is in no log, file or prompt.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

from hireloop import ai

INSTANCES = Path.home() / ".ccs" / "instances"
FILE = "claude-login.txt"
VARIABLE = "CLAUDE_CONFIG_DIR"


def choices() -> list[str]:
    """The names of the login folders; nothing in them is opened."""
    return sorted(p.name for p in INSTANCES.iterdir() if p.is_dir()) if INSTANCES.is_dir() else []


def chosen(folder: Path) -> str:
    """"" is the normal login."""
    try:
        return (folder / FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def choose(folder: Path, name: str) -> bool:
    if name and name not in choices():
        return False
    (folder / FILE).write_text(name, encoding="utf-8")
    if name:
        os.environ[VARIABLE] = str(INSTANCES / name)  # calls and runs inherit it
    else:
        os.environ.pop(VARIABLE, None)
    return True


def apply(folder: Path) -> None:
    """At the start. A login folder the app was started with becomes the setting, if there is none yet."""
    if not (folder / FILE).exists():
        given = Path(os.environ.get(VARIABLE) or "")
        if given.name in choices() and given.resolve() == (INSTANCES / given.name).resolve():
            (folder / FILE).write_text(given.name, encoding="utf-8")
    if not (folder / FILE).exists():
        return
    if name := chosen(folder):
        # A folder that is gone stays named: nothing is called then (`gone`), never quietly another account.
        os.environ[VARIABLE] = str(INSTANCES / name)
    else:  # "normal" was chosen: it decides, whatever the app was started with
        os.environ.pop(VARIABLE, None)


def gone(folder: Path) -> str:
    """What to say when the chosen login folder is not there; "" when all is well."""
    name = chosen(folder)
    if not name or name in choices():
        return ""
    return f'The Claude login "{name}" is not there any more. Choose another login on this screen.'


def status() -> dict:
    """What `claude auth status` says: loggedIn and the account. {} when it cannot be told."""
    command = shutil.which("claude")
    if not command or os.environ.get("HIRELOOP_NO_OUTSIDE"):
        return {}
    env = {name: value for name, value in os.environ.items() if name not in ai.DROPPED_ENV}
    try:
        done = subprocess.run([command, "auth", "status", "--json"], capture_output=True, encoding="utf-8",
                              errors="replace", env=env, timeout=30)
        said = json.loads(done.stdout)
        return {"loggedIn": said.get("loggedIn") is True, "email": said.get("email")}
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return {}


def shown(folder: Path) -> dict:
    """For the first screen. A session that ran out may still read as signed in: the first call says it then."""
    name, message = chosen(folder), gone(folder)
    found = {} if message else status()
    if found.get("loggedIn") is False:
        message = ai.plain("logged_out")
        if name:
            message = message.replace("type claude,", f"type ccs {name},")
    return {"message": message, "email": found.get("email") if found.get("loggedIn") else None,
            "chosen": name, "choices": choices()}
