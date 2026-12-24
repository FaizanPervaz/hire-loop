"""arch, B1: a locked box that asks the PERSON something is not the site's to answer."""

import pytest

from tests.test_arch_candidate import fill


@pytest.mark.parametrize("label, value", [("When can you start?*", "2026-12-24"), ("Country of residence*", "Germany"),
                                          ("How many years of experience do you have?*", "0")])
def test_a_locked_box_with_a_question_to_the_person_is_shown_to_them(monkeypatch, tmp_path, label, value):
    end, held = fill(monkeypatch, tmp_path, f'<label for="q">{label}</label><input id="q" value="{value}" readonly required>')
    assert held["q"] == value  # nobody can change it by typing
    assert end["outcome"] == "needs_person", end["outcome"]


def test_a_locked_box_about_the_job_stays_quiet(monkeypatch, tmp_path):
    end, held = fill(monkeypatch, tmp_path, '<label for="q">Requisition</label><input id="q" value="REQ-77" readonly>')
    assert held["q"] == "REQ-77" and end["outcome"] == "ready"
