"""may_write: after the window, a box the person chose or emptied in an earlier window is not written,
also when it now reads as empty and the note of the latest window has nothing on it (arch)."""

from types import SimpleNamespace

import pytest

from hireloop import agent

BOX = SimpleNamespace(key="town", occurrence=0)


def run(window_places=(), emptied=(), handed_over=True, touched=False):
    it = agent.Run.__new__(agent.Run)
    it.handed_over, it.window_places, it.emptied = handed_over, set(window_places), set(emptied)
    it.stands, it.boxes_of, it.frame = lambda field: "", lambda field: ["box"], None  # reads empty
    it.controls = SimpleNamespace(touched=lambda box, frame: (touched, ""))
    return it


@pytest.mark.parametrize("earlier", [{"window_places": [("town", 0)]}, {"emptied": [("town", 0)]}],
                         ids=["chosen there", "emptied there"])
def test_a_box_of_an_earlier_window_is_not_written(earlier):
    assert run(**earlier).may_write(BOX) is False


def test_another_empty_untouched_box_may_be_written_and_without_a_window_any():
    assert run(window_places=[("city", 0)]).may_write(BOX) is True
    assert run(window_places=[("town", 0)], handed_over=False).may_write(BOX) is True


def test_a_box_a_hand_touched_is_not_written():
    assert run(touched=True).may_write(BOX) is False
