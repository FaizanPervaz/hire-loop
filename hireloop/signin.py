"""Step 2: the person signs in themselves (ini-51r.44, arch G1 to G3 and G9 to G12).

The app presses nothing, stores no password and reads no value of any box in that window. Here: who may
get such a window, the person's yes for a portal, and which hosts are the portal's own.
"""

import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

_LOCAL = ("127.0.0.1", "localhost")
_NEVER = ("linkedin.com", "indeed.com")  # their rules forbid automated use: only the link (G2)
_YES = "signins.json"  # in the person's own folder; "delete everything" removes it
ASK = ("You sign in yourself. After that hireloop fills the form with your account. Some sites restrict "
       "accounts for automated use; you decide.")


def may_sign_in(url: str, profile_path, private: bool) -> bool:
    """Only a real person's profile, or 127.0.0.1; never LinkedIn or Indeed. Anything unknown refuses."""
    host = (urlsplit(url or "").hostname or "").lower()
    if not host or any(host == never or host.endswith("." + never) for never in _NEVER):
        return False
    try:
        profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    return host in _LOCAL or bool(private) and profile.get("fictional") is False


def _said(folder) -> list:
    try:
        return list(json.loads((Path(folder) / _YES).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return []


def said_yes(folder, host: str) -> bool:
    return host in _said(folder)


def say_yes(folder, host: str) -> None:
    (Path(folder) / _YES).write_text(json.dumps(sorted({*_said(folder), host})), encoding="utf-8")


def portal_hosts(urls, systems=()) -> set[str]:
    """The portal's own hosts, wide on purpose (arch c): inside them the window refuses more, not less.

    Those of the wall, the job link and the form's frame, every known system, and every host that shares
    the last two labels with one of the first three.
    """
    found = set(systems)
    for url in urls:
        host = (urlsplit(url or "").hostname or "").lower()
        if not host:
            continue
        found.add(host)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if "." in host:
                found.add(".".join(host.split(".")[-2:]))
    return found
