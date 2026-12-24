"""arch: a mark that could not be read is not "no mark": the box must not go to an AI that would misread it."""
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from hireloop.controls import Controls
from tests.test_human_check import PERSON, boxes, once


def test_a_mark_that_could_not_be_read_once_still_counts(tmp_path, monkeypatch):
    from hireloop import agent
    real, late = Controls.find, []
    marked = agent.Run.marked_check

    def look(self, field):
        def slow(controls, *args, **kwargs):
            if field.label.startswith("What is") and not late:
                late.append(1)
                raise PlaywrightTimeout("planted")
            return real(controls, *args, **kwargs)
        monkeypatch.setattr(Controls, "find", slow)
        try:
            return marked(self, field)
        finally:
            monkeypatch.setattr(Controls, "find", real)
    monkeypatch.setattr(agent.Run, "marked_check", look)
    end, typed, got, _ = once(tmp_path, monkeypatch, PERSON + boxes(["What is 3 + 4?"], 'name="captcha_answer"'), "years_experience")
    assert late and typed == [] and got == [], (end["outcome"], typed, got)
