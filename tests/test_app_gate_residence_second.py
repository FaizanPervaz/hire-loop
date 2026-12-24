"""The gate through the started app (app_gate.py): residence, the second company."""

from tests.app_gate import run_part


def test_residence_second_company(tmp_path, monkeypatch):
    run_part("country_of_residence", False, "second", tmp_path, monkeypatch)
