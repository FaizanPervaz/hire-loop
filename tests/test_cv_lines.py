"""The CV's lines: made once, without the person's contact details, and kept out of the log."""

import json

from hireloop import ai, cvlines
from hireloop.app import home
from tests.test_cv import pdf

CV = ["Zelphira Quorvane", "zelphira@example.com | +1 415 555 0132 | github.com/zelphira",
      "Experience", "Backend engineer, Brimco (2021 to 2024)", "- Built a WebSocket feed in Python for",
      "live prices", "- Want to learn Rust", "Skills", "Python, TypeScript, PostgreSQL"]
PROFILE = {"facts": {"first_name": "Zelphira", "last_name": "Quorvane", "email": "zelphira@example.com"}}


class Log:
    def __init__(self):
        self.lines = []

    def write(self, event, **fields):
        self.lines.append(fields)


def stand_in(monkeypatch, asked):
    def ask(**kwargs):
        asked.append(kwargs["prompt"])
        kwargs["log"].write("ai_call", prompt=kwargs["prompt"], reply="x")
        given = json.loads(kwargs["prompt"])
        return {"lines": [{"n": n, "kind": "job" if "Built" in text else "other", "not_done": "Want" in text}
                          for n, text in given if "Skills" != text]}

    monkeypatch.setattr(ai, "ask", ask)


def test_lines_are_made_once_without_contact_details_and_never_logged(tmp_path, monkeypatch):
    pdf(tmp_path / "cv.pdf", CV)
    (tmp_path / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
    asked, log = [], Log()
    stand_in(monkeypatch, asked)
    made = cvlines.lines(tmp_path, log)
    assert len(asked) == 1 and cvlines.lines(tmp_path, log) == made == cvlines.stored(tmp_path) and len(asked) == 1
    for detail in ("Zelphira", "Quorvane", "example.com", "555", "github"):
        assert detail.lower() not in asked[0].lower(), detail
    by_text = {line["text"]: line for line in made}
    assert by_text["Built a WebSocket feed in Python for live prices"]["kind"] == "job"
    assert by_text["Want to learn Rust"]["not_done"] is True
    assert by_text["Skills"]["kind"] == "other" and by_text["Skills"]["not_done"] is True  # nothing was said of it
    assert "WebSocket" not in json.dumps(log.lines)


def test_a_new_cv_is_read_again_and_no_cv_asks_nothing(tmp_path, monkeypatch):
    asked = []
    stand_in(monkeypatch, asked)
    assert cvlines.lines(tmp_path, Log()) == [] and asked == []
    pdf(tmp_path / "cv.pdf", CV)
    cvlines.lines(tmp_path, Log())
    pdf(tmp_path / "cv.pdf", CV + ["Designer, Otherco"])
    assert cvlines.stored(tmp_path) == []  # the old lines say nothing about the new file
    cvlines.lines(tmp_path, Log())
    assert len(asked) == 2


def test_the_lines_go_with_the_persons_data(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    (folder / cvlines.FILE).write_text("{}", encoding="utf-8")
    home.delete_everything(folder)
    assert not (folder / cvlines.FILE).exists()
