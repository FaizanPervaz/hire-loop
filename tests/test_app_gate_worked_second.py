"""The gate through the started app (app_gate.py): worked, the second company."""

from tests.app_gate import run_part


def test_worked_second_company(tmp_path, monkeypatch):
    run_part("phone_country", True, "second", tmp_path, monkeypatch)
