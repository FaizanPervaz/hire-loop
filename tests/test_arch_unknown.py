"""arch: an unread page, where the first tests do not go: the help window, the comparison agent, odd frames."""
from hireloop import pause
from hireloop.restricted import UNKNOWN, UNREAD
from tests.test_pause import passes, run, says, site  # noqa: F401
from tests.test_baseline import apply, page  # noqa: F401


def test_one_unread_look_in_the_help_window_does_not_break_it(site, tmp_path, monkeypatch):
    """The page is on its way after the person's click: one look says nothing, the next one does."""
    real, after = pause.look, []

    def look(shown):
        if after and after[0] < 2:
            after[0] += 1
            return UNKNOWN
        return real(shown)
    monkeypatch.setattr(pause, "look", look)
    end, _, _ = run(site, tmp_path, says({"do": "show"}, runs=tmp_path / "runs"), lambda p: (passes(p), after.append(0)))
    assert end["outcome"] == "ready", end["reason"]


def test_the_comparison_agent_says_the_same_on_a_page_nobody_could_read(page, tmp_path, monkeypatch):
    from tests.test_baseline import fill_required
    monkeypatch.setattr(pause, "look", lambda shown: UNKNOWN)
    end, _ = apply(page, tmp_path, monkeypatch, fill_required)
    assert (end["outcome"], end["reason"]) == ("needs_person", UNREAD)
