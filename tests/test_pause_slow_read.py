"""Why test_nobody_comes_and_nobody_could_answer can be red on a starved PC (ini-51r.44).

A check page with no fields is known by its words, read within 2 s. When the read is late, look() says None
and the agent takes that for "no check". Three looks happen in such a run; when all three are late the run
ends "failed: no application form" and the person is never asked. Planted here instead of load.
"""

import pytest

from tests.test_pause import run, says, site  # noqa: F401


@pytest.mark.parametrize("late", [2, 3])
def test_a_check_page_that_is_slow_to_read_is_still_a_check(site, tmp_path, monkeypatch, late):
    from hireloop import pause
    monkeypatch.setattr(pause, "WAIT_S", 2)
    real, seen = pause.look, []

    def look(page):
        seen.append(1)
        return None if len(seen) <= late else real(page)

    monkeypatch.setattr(pause, "look", look)
    end, waits, _ = run(site, tmp_path, says(runs=tmp_path / "runs"))
    assert (end["outcome"], end["reason"]) == ("needs_person", "captcha") and len(waits) == 2
