"""Messages from the app to a run, one JSON line each on the run's standard input (systemdesign §15).

Only a known kind that is being waited for is taken. Anything else is ignored and
remembered by why it was ignored, never by what it held.
"""

import json
import os
import queue
import threading
import time

from hireloop.profile import LENT

LIMIT = 1024 * 1024  # bytes in one line: long answers in any script


def _lent_part(value, texts: bool) -> bool:
    return isinstance(value, dict) and all(
        key.endswith("|" + LENT) and isinstance(item, str) and (texts or item) for key, item in value.items())


# kind -> whether the rest of the message has the right shape
KINDS = {
    "go_on": lambda m: True,
    "show": lambda m: True,
    "code": lambda m: isinstance(m.get("value"), str) and 0 < len(m["value"]) <= 64,
    "lent": lambda m: _lent_part(m.get("answer_book"), True) and _lent_part(m.get("agreed"), False),
}


def own_input():
    """The app's pipe, taken away from the standard input: a child process that inherited it would hang on
    Windows while our thread reads it, and could read what the person sent. Every child gets an empty input."""
    mine = os.dup(0)  # not inheritable
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)  # on Windows this also sets the standard handle that children are given
    os.close(empty)
    return os.fdopen(mine, "rb")


class Channel:
    def __init__(self, stream):
        self.ignored: list[str] = []  # why, never what
        self._lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream) -> None:
        try:
            for line in stream:
                self._lines.put(line)
        except (OSError, ValueError):  # the pipe is gone
            pass
        self._lines.put(None)

    def _parse(self, line) -> dict | None:
        """One line, UTF-8 when it comes as bytes (the pipe's own encoding is never trusted)."""
        if len(line if isinstance(line, bytes) else line.encode("utf-8")) > LIMIT:
            self.ignored.append("too long")
            return None
        try:
            message = json.loads(line.decode("utf-8") if isinstance(line, bytes) else line)
            shape = KINDS.get(message.get("do"))
        except (ValueError, AttributeError, TypeError, RecursionError):
            self.ignored.append("broken")
            return None
        if shape is None or not shape(message):
            self.ignored.append("unknown")
            return None
        return message

    def drop_waiting(self) -> None:
        """What came before it was asked for is not an answer to the question asked next."""
        while not self._lines.empty():
            if self._lines.get() is None:
                self._lines.put(None)
                return
            self.ignored.append("unasked")

    def expect(self, kind, timeout: float) -> dict | None:
        """The next message of this kind (or one of these), or None when the time is up or the app is gone."""
        kinds = (kind,) if isinstance(kind, str) else kind
        until = time.monotonic() + timeout
        while (left := until - time.monotonic()) > 0:
            try:
                line = self._lines.get(timeout=left)
            except queue.Empty:
                break
            if line is None:
                self._lines.put(None)
                break
            message = self._parse(line)
            if message and message["do"] in kinds:
                return message
            if message:
                self.ignored.append("unasked")
        return None
