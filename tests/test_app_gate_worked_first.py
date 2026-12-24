"""The gate through the started app (app_gate.py): worked, the first company."""

from tests.app_gate import run_part


def test_worked_first_company(tmp_path, monkeypatch):
    run_part("phone_country", True, "first", tmp_path, monkeypatch)
