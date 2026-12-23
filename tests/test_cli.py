"""Tests for the command line."""

import sys
import types

import pytest

from hireloop import cli


@pytest.mark.parametrize(
    "argv, module",
    [
        (["run", "https://x.test/j"], "agent"),
        (["baseline", "https://x.test/j"], "baseline"),
        (["report", "runs"], "report"),
        (["cache", "show"], "cache"),
        (["cache", "rollback", "3", "--cache", "d"], "cache"),
    ],
)
def test_each_command_reaches_its_module(monkeypatch, argv, module):
    seen = []
    fake = types.SimpleNamespace(command=lambda args: seen.append(args) or 2)
    monkeypatch.setitem(sys.modules, f"hireloop.{module}", fake)
    assert cli.main(argv) == 2
    assert seen[0].command == argv[0]


@pytest.mark.parametrize("argv", [[], ["nope"], ["run"], ["cache"], ["cache", "rollback", "x"]])
def test_bad_usage_exits_3(argv):
    with pytest.raises(SystemExit) as exit_:
        cli.main(argv)
    assert exit_.value.code == 3


def test_an_unbuilt_command_fails_and_says_so(monkeypatch, capsys):
    monkeypatch.setitem(cli._MODULES, "run", "not_there")
    assert cli.main(["run", "u"]) == 1
    assert "not built yet" in capsys.readouterr().err
