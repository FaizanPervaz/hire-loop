"""Raw run logs (systemdesign 6 and 7): writer, reader, path hash, token totals.

A log is evidence: it is created once, appended line by line and never rewritten.
"""

import hashlib
import contextlib
import json
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

EVENTS = frozenset(
    {"run_start", "step", "ai_call", "human_help", "error", "cache_refused", "cache_saved", "run_end", "ai_refused",
     "channel", "read_again"}
)
TOKEN_FIELDS = ("input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens")


def path_hash(lines: list[dict]) -> str:
    """Hash the route a run took: its step lines without times, tokens or answers."""
    steps = [
        [line.get(key) for key in ("kind", "page", "target", "method", "level")]
        for line in lines
        if line.get("event") == "step"
    ]
    compact = json.dumps(steps, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(compact.encode("utf-8")).hexdigest()


def totals(lines: list[dict]) -> dict:
    """Total the ai_call lines.

    A token count of None adds nothing and clears ``tokens_known``, so the sums are
    then "at least". ``list_cost_usd`` is None when a call with known tokens has no
    price: an unknown cost is never shown as zero.
    """
    calls = [line for line in lines if line.get("event") == "ai_call"]
    out = {"ai_calls": len(calls)}
    for name in TOKEN_FIELDS:
        out[name] = sum(call.get(name) or 0 for call in calls)
    out["total_tokens"] = sum(out[name] for name in TOKEN_FIELDS)
    out["tokens_known"] = all(
        call.get("tokens_known") is True and all(call.get(name) is not None for name in TOKEN_FIELDS)
        for call in calls
    )
    unpriced = any(c.get("list_cost_usd") is None and c.get("tokens_known") is True for c in calls)
    out["list_cost_usd"] = None if unpriced else sum(c.get("list_cost_usd") or 0.0 for c in calls)
    return out


def counter_text(total: dict, seconds: float) -> str:
    """One line for the terminal: tokens, list-price cost, AI calls, seconds."""
    least = "" if total["tokens_known"] else "at least "
    cost = total["list_cost_usd"]
    money = "unknown" if cost is None else f"{least}${cost:.4f}"
    return (
        f"tokens {least}{total['total_tokens']} | list-price equivalent {money} | "
        f"AI calls {total['ai_calls']} | {seconds:.0f} s"
    )


def _slug(part: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (part or "").lower()).strip("-")[:40] or "unknown"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class LiveCounter:
    """The one terminal line: totals from the run log, the seconds, and what is happening now.

    On a terminal the line is redrawn in place, also while nothing is logged. Elsewhere each new
    activity is a plain line.
    """

    def __init__(self, stream, started: float, tick: float = 1.0):
        self.stream, self.started = stream, started
        self.total, self.what, self.held = totals([]), "starting", False
        self.live = bool(getattr(stream, "isatty", lambda: False)())
        self._lock, self._done = threading.Lock(), threading.Event()
        if self.live:
            threading.Thread(target=self._tick, args=(tick,), daemon=True).start()

    def _tick(self, every: float) -> None:
        while not self._done.wait(every):
            with self._lock:
                if not self.held and not self._done.is_set():
                    self._draw()

    def _draw(self, end: str = "") -> None:
        text = f"{counter_text(self.total, time.monotonic() - self.started)} | {self.what}"
        if self.live:  # one line only: a wrapped line cannot be redrawn
            width = shutil.get_terminal_size((120, 20)).columns - 1
            self.stream.write(f"\r{text[:width]:<{width}}{end}")
        else:
            self.stream.write(text + "\n")
        self.stream.flush()

    def update(self, total: dict | None = None, what: str | None = None) -> None:
        with self._lock:
            changed = (what is not None and what != self.what) or (total is not None and total != self.total)
            self.total, self.what = total or self.total, what or self.what
            if not self.held and (self.live or changed):
                self._draw()

    def hold(self, held: bool) -> None:
        """Stop drawing, ending the line, so that a question is never written over."""
        with self._lock:
            if held and self.live and not self.held:
                self._draw("\n")
            self.held = held

    def close(self) -> None:
        with self._lock:
            if not self._done.is_set() and self.live:
                self._draw("\n")
            self._done.set()


class RunLog:
    """One run's ``runs/<run_id>.jsonl``.

    ``counter`` is a text stream that gets the live token counter, or None.
    """

    def __init__(self, runs_dir="runs", *, site: str | None = None, company: str | None = None, counter=None, tick: float = 1.0):
        start = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.run_id = f"{start}-{_slug(site)}-{_slug(company)}-{secrets.token_hex(2)}"
        directory = Path(runs_dir)
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{self.run_id}.jsonl"
        self.lines: list[dict] = []
        self._started = time.monotonic()
        self._screen = None if counter is None else LiveCounter(counter, self._started, tick)
        # "x": never open an existing log for writing.
        self._file = self.path.open("x", encoding="utf-8", newline="\n", errors="backslashreplace")

    def write(self, event: str, **fields) -> dict:
        """Append one line, flush it and return it."""
        if event not in EVENTS:
            raise ValueError(f"unknown event: {event}")
        line = {"ts": _now(), "run_id": self.run_id, "seq": len(self.lines), "event": event}
        clash = line.keys() & fields.keys()
        if clash:
            raise ValueError(f"reserved field: {sorted(clash)}")
        line.update(fields)
        self._file.write(json.dumps(line, ensure_ascii=False, allow_nan=False) + "\n")
        self._file.flush()
        self.lines.append(line)
        if self._screen is not None:
            what = None
            if event == "step":
                what = f"{fields.get('kind')} {fields.get('target')}"[:60]
            elif event == "run_end":
                what = f"done: {fields.get('outcome')}"
            self._screen.update(totals(self.lines), what)
        return line

    def doing(self, what: str) -> None:
        """Show what is about to happen; it is not a log line."""
        if self._screen is not None:
            self._screen.update(what=what)

    @contextlib.contextmanager
    def paused(self):
        """Keep the counter off the terminal while a person is being asked."""
        if self._screen is not None:
            self._screen.hold(True)
        try:
            yield
        finally:
            if self._screen is not None:
                self._screen.hold(False)

    def end(
        self,
        *,
        outcome: str,
        reason: str | None = None,
        success: dict | None = None,
        wrong_answers: int | None = None,
    ) -> dict:
        """Write run_end with the totals, duration, help count and path hash, then close.

        ``wrong_answers`` is the count against a person's expected answers, or None
        when the job was not checked.
        """
        line = self.write(
            "run_end",
            outcome=outcome,
            reason=reason,
            success=success,
            wrong_answers=wrong_answers,
            **totals(self.lines),
            duration_ms=round((time.monotonic() - self._started) * 1000),
            human_help=sum(entry["event"] == "human_help" for entry in self.lines),
            path_hash=path_hash(self.lines),
            # Boxes the product worked out itself: a "ready" with them is told apart in the numbers (arch W2).
            worked_out=sum(x["event"] == "step" and x.get("kind") == "fill" and bool((x.get("detail") or {}).get("draft"))
                           for x in self.lines),
        )
        self.close()
        return line

    def close(self) -> None:
        """Close the file. A run closed without run_end counts as crashed."""
        if self._screen is not None:
            self._screen.close()
        self._file.close()


def read_run(path) -> tuple[list[dict], bool]:
    """Read one log. Returns its readable lines and whether any line was damaged."""
    lines, damaged = [], False
    for raw in Path(path).read_bytes().split(b"\n"):
        if not raw.strip():
            continue
        try:
            line = json.loads(raw.decode("utf-8"))
        except ValueError:
            damaged = True
            continue
        if isinstance(line, dict):
            lines.append(line)
        else:
            damaged = True
    return lines, damaged

