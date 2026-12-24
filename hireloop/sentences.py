"""The sentences made from the CV, and what the person did to them.

``cv.sentences.json`` is made with the CV lines and made again with every new CV. ``cv.sentences.yours.json``
holds what the person changed or struck out, by the words of the CV line, so that it survives a new read: a
struck sentence never comes back from the same line, a changed one stays as typed. Both lie in the person's
folder; nothing of either goes into a log.
"""

import hashlib
import json
import os
from pathlib import Path

from hireloop import cvlines

MADE = "cv.sentences.json"
YOURS = "cv.sentences.yours.json"
MAX_CHARS = 600


def _read(path: Path, otherwise: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return otherwise


def _yours(folder: Path) -> dict:
    return {"changed": {}, "struck": []} | _read(folder / YOURS, {})


def listed(folder: Path | str) -> list[dict]:
    """``[{"line", "text", "yours", "struck"}]`` for the start list, struck ones included; [] when the files
    are not of the CV that lies there."""
    folder = Path(folder)
    words = {line["n"]: line["text"] for line in cvlines.stored(folder)}
    made = _read(folder / MADE, {})
    try:
        current = made.get("sha256") == hashlib.sha256((folder / "cv.pdf").read_bytes()).hexdigest()
    except OSError:
        current = False
    if not words or not current:
        return []
    said = {s["line"]: s["text"] for s in made.get("sentences", []) if s.get("line") in words and s.get("text")}
    mine = _yours(folder)
    found = []
    for n, line in words.items():
        typed = mine["changed"].get(line)
        if typed or n in said:
            found.append({"line": n, "text": typed or said[n], "yours": bool(typed), "struck": line in mine["struck"]})
    return sorted(found, key=lambda s: s["line"])


def sentences(folder: Path | str) -> list[dict]:
    """``[{"line", "text", "yours"}]``: what may go into a box."""
    return [{k: s[k] for k in ("line", "text", "yours")} for s in listed(folder) if not s["struck"]]


def _save(folder: Path, mine: dict) -> None:
    temporary = folder / (YOURS + ".tmp")
    temporary.write_text(json.dumps(mine, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, folder / YOURS)


def _words_of(folder: Path, n) -> str | None:
    return next((line["text"] for line in cvlines.stored(folder) if line["n"] == n), None)


def change(folder: Path | str, n: int, text: str) -> bool:
    """The person's own words for the sentence of CV line ``n``; False when there is no such line or no text."""
    folder, text = Path(folder), str(text).strip()
    line = _words_of(folder, n)
    if line is None or not 0 < len(text) <= MAX_CHARS:
        return False
    mine = _yours(folder)
    mine["changed"][line] = text
    _save(folder, mine)
    return True


def strike(folder: Path | str, n: int, struck: bool = True) -> bool:
    folder = Path(folder)
    line = _words_of(folder, n)
    if line is None:
        return False
    mine = _yours(folder)
    mine["struck"] = [other for other in mine["struck"] if other != line] + ([line] if struck else [])
    _save(folder, mine)
    return True
