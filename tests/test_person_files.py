"""The answers saved at the terminal belong to the person: they go with a delete and stay in their own folder."""

import argparse
import json

from hireloop import cli, person
from hireloop.app import home


def test_delete_everything_takes_the_answers_of_the_terminal_too(tmp_path):
    folder = home.resolve(str(tmp_path / "home"))
    for name in ("profile.json", "profile.answers.json", "profile.answers.json.tmp"):
        (folder / name).write_text("{}", encoding="utf-8")
    home.delete_everything(folder)
    assert not list(folder.glob("profile*"))


def test_assist_reads_the_answers_beside_the_profile_of_home(tmp_path, monkeypatch):
    mine = tmp_path / "home"
    mine.mkdir()
    (mine / "profile.json").write_text(json.dumps({"id": "one"}), encoding="utf-8")
    seen = {}
    monkeypatch.setattr(person, "at_terminal", lambda stream: True)
    monkeypatch.setattr("hireloop.agent.command", lambda args: seen.update(path=args.person.path) or 0)
    cli.main(["run", "https://jobs.example.test/1", "--assist", "--home", str(mine)])
    assert seen["path"] == mine.resolve() / "profile.answers.json"
