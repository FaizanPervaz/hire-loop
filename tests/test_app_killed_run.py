"""A run that was killed: its card says it stopped and what to do, never the last thing it was doing."""

import json
import time

from hireloop.app import jobs


class Ended:
    pid = 0

    def poll(self):
        return 0


def test_the_card_of_a_killed_run_says_so(tmp_path, monkeypatch):
    def start(link, *args, **kwargs):
        lines = [{"event": "run_start", "agent": "learn", "run_id": "r1", "ts": "2026-12-24T10:00:00+00:00",
                  "url": link, "job": {"url": link, "site_type": "practice", "company": "acme", "job_id": "1"}},
                 {"event": "step", "kind": "fill", "ok": True, "target": "email", "method": "set_value", "page": 0,
                  "ts": "2026-12-24T10:00:01+00:00", "detail": {"label": "Email", "actual": "a@b.c"}}]
        (tmp_path / "runs" / "r1.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        (tmp_path / "last-run.txt").write_text("r1\n", encoding="utf-8")
        return Ended()

    queue = jobs.Jobs(tmp_path, start=start)
    job = queue.add("https://jobs.example.test/1")
    for _ in range(100):
        if job["state"] not in ("waiting", "working"):
            break
        time.sleep(0.1)
    shown = queue.show(job)
    assert shown["state"] == "could_not"
    assert shown["now"] == "This run stopped before it finished. Nothing was submitted. Start it again."
