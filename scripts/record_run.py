"""Record one agent run on the LOCAL form: video, terminal text, raw run log, checksums.

    python scripts/record_run.py --out recordings/first --cache cache-record

One command makes one folder. Nothing is cut or edited. The browser is headless,
so the operator's screen is never used. Every terminal line starts with the
seconds since the start of the run, so the live token counter can be read.
"""

import argparse
import glob
import hashlib
import shutil
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from experiments.local_form import PATH
from experiments.local_form.__main__ import make_server
from hireloop import agent
from hireloop.browser import SUBMIT_BARRIER


class TimedTerminal:
    """Writes each output segment (the counter rewrites its line with \\r) with a time in front."""

    def __init__(self, file, started: float):
        self.file, self.started, self.buffer = file, started, ""

    def write(self, text: str) -> int:
        self.buffer += text
        parts = self.buffer.replace("\r", "\n").split("\n")
        self.buffer = parts.pop()
        for part in parts:
            if part.strip():
                self.file.write(f"{time.monotonic() - self.started:8.2f}s  {part.rstrip()}\n")
        self.file.flush()
        return len(text)

    def flush(self) -> None:
        self.file.flush()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(prog="record_run.py")
    parser.add_argument("--out", required=True, help="a new folder for this recording")
    parser.add_argument("--cache", default="cache-record", metavar="DIR")
    parser.add_argument("--profile", default="profiles/test.json", metavar="FILE")
    args = parser.parse_args()

    folder = Path(args.out)
    if folder.exists():
        print(f"{folder} exists; give a new folder", file=sys.stderr)
        return 3
    (folder / "video").mkdir(parents=True)
    runs = folder / "runs-original"

    server = make_server(port=0)
    url = f"http://127.0.0.1:{server.server_port}{PATH}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    started = time.monotonic()
    terminal_file = (folder / "terminal.txt").open("w", encoding="utf-8")
    terminal = TimedTerminal(terminal_file, started)
    terminal.write(f"recording {folder.name} of {url}\n")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900},
                                          record_video_dir=str(folder / "video"),
                                          record_video_size={"width": 1280, "height": 900})
            context.add_init_script(SUBMIT_BARRIER)
            page = context.new_page()
            end = agent.run(page, url, cache_dir=args.cache, profile_path=args.profile,
                            runs_dir=runs, counter=terminal)
            terminal.write(f"outcome {end.get('outcome')}: {end.get('reason') or ''}\n")
            context.close()  # the video file is written when the context closes
            browser.close()
    finally:
        server.shutdown()
        terminal.write(f"finished in {time.monotonic() - started:.1f}s\n")
        terminal_file.close()

    raw = sorted(glob.glob(str(runs / "*.jsonl")), key=lambda p: Path(p).stat().st_mtime)
    if raw:
        shutil.copy2(raw[-1], folder / "raw-run.jsonl")
    lines = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"):
        lines.append(f"{sha256(path)}  {path.relative_to(folder).as_posix()}")
    (folder / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"recording in {folder}")
    return 0 if end.get("outcome") == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
