"""arch: the last look is the same for both agents; it must not fail the comparison agent by an error of its own."""

import inspect

from hireloop import agent, baseline
from tests.test_baseline import apply, page  # noqa: F401


def test_its_step_takes_whatever_the_shared_code_hands_it():
    ours, theirs = (inspect.signature(owner.step).parameters for owner in (agent.Run, baseline.Baseline))
    assert set(ours) <= set(theirs)


def test_a_value_the_page_drops_once_is_put_back_and_ready(page, tmp_path, monkeypatch):
    """The page empties a box once after the fill. Both agents fill it again; no TypeError may hide in the log."""
    from tests.test_baseline import fill_required
    real, dropped = baseline.Baseline.check_kept, []

    def drop_first(self):
        if self.filled and not dropped:
            dropped.append(1)
            self.page.evaluate("() => { const e = document.getElementById('first_name'); e.value = ''; }")
        return real(self)

    monkeypatch.setattr(baseline.Baseline, "check_kept", drop_first)
    end, lines = apply(page, tmp_path, monkeypatch, fill_required)
    errors = [x.get("message") for x in lines if x["event"] == "error"]
    assert dropped and end["outcome"] == "ready", (end["reason"], errors)
    assert not any("TypeError" in str(e) for e in errors), errors
