"""Several runs: one works, a few wait for the person, never two on one site (ini-51r.44, A13)."""

import json
import time

from hireloop.app import home, view
from tests.test_app import app  # noqa: F401  (fixtures)


class Run:
    """A run that writes its log like the real one and ends when told."""

    def __init__(self, app, link, waits):
        self.ident = f"r{len(app.started)}"
        self.path = app.folder / "runs" / f"{self.ident}.jsonl"
        self.path.parent.mkdir(exist_ok=True)
        self.lines = [{"event": "run_start", "job": {"company": "c"}, "url": link}]
        if waits:
            self.lines.append({"event": "human_help", "reason": "a check for humans", "need": "check", "waiting": True})
        self.write()
        app.jobs._output(app.jobs._local.job).write_text(self.ident + "\n", encoding="utf-8")
        self.ended, self.sent = False, []
        self.stdin = self

    def write(self, data=None):
        if data is not None:
            self.sent.append(json.loads(data))
        else:
            self.path.write_text("".join(json.dumps(x) + "\n" for x in self.lines), encoding="utf-8")

    def flush(self):
        pass

    def poll(self):
        return 0 if self.ended else None


def queue(app, monkeypatch, links, waits):
    app.started = {}
    monkeypatch.setattr(app.jobs, "_end", lambda process: setattr(process, "ended", True))

    def start(link, *args, **kwargs):
        app.started[link] = Run(app, link, waits(link))
        return app.started[link]

    app.jobs.start = start
    return [app.jobs.add(link) for link in links]


def settle(condition):
    for _ in range(100):
        if condition():
            return True
        time.sleep(0.1)
    return False


def test_a_run_that_waits_lets_the_next_one_work_but_not_on_the_same_site(app, monkeypatch):
    a, same, other = queue(app, monkeypatch, ["https://one.test/a", "https://one.test/b", "https://two.test/c"],
                           waits=lambda link: link.endswith("/a"))
    assert settle(lambda: a["state"] == "needs_you" and other["state"] == "working")
    assert same["state"] == "waiting" and "https://one.test/b" not in app.started


def test_no_more_than_three_wait_and_one_works(app, monkeypatch):
    jobs = queue(app, monkeypatch, [f"https://s{n}.test/x" for n in range(6)], waits=lambda link: True)
    assert settle(lambda: [j["state"] for j in jobs].count("needs_you") == 3)
    time.sleep(1.5)
    assert [j["state"] for j in jobs] == ["needs_you"] * 3 + ["waiting"] * 3


def test_what_the_person_does_reaches_only_that_run(app, monkeypatch):
    a, b = queue(app, monkeypatch, ["https://one.test/a", "https://two.test/b"], waits=lambda link: True)
    assert settle(lambda: a["state"] == b["state"] == "needs_you")
    assert app.tell(b["id"], {"do": "code", "value": "123456"}) == {}
    assert app.started["https://two.test/b"].sent == [{"do": "code", "value": "123456"}]
    assert app.started["https://one.test/a"].sent == []
    assert app.show(a)["needs"]["why"] == "a check for humans" and app.show(a)["now"] == "Needs you for a moment"


def test_closing_ends_every_run(app, monkeypatch):
    jobs = queue(app, monkeypatch, ["https://one.test/a", "https://two.test/b"], waits=lambda link: True)
    assert settle(lambda: all(j["state"] == "needs_you" for j in jobs))
    app.jobs.close()
    assert all(run.ended for run in app.started.values())


def test_a_run_that_no_longer_waits_is_working_again():
    waiting = {"event": "human_help", "reason": "r", "waiting": True}
    assert view.waits([waiting]) and view.waits([waiting, waiting | {"waiting": False}]) is None
    assert view.waits([waiting, {"event": "run_end"}]) is None


def test_the_host_of_the_form_counts_not_only_the_link(app):
    """arch W2: two company pages that lead to one system meet on the form's host."""
    jobs = app.jobs
    jobs.items[:] = [{"id": "j1", "host": "a.test", "form_host": "forms.test", "state": "needs_you"},
                     {"id": "j2", "host": "forms.test", "state": "waiting"},
                     {"id": "j3", "host": "b.test", "state": "waiting"}]
    with jobs.lock:
        assert jobs._next()["id"] == "j3"
        jobs.items.append({"id": "j0", "host": "b.test", "form_host": "forms.test", "state": "done"})
        assert jobs._next() is None  # b.test is known to lead there too
        jobs.items.clear()
