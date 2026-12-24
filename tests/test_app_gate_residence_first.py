"""The gate through the started app (app_gate.py): residence, the first company."""

from tests.app_gate import run_part


def test_residence_first_company(tmp_path, monkeypatch):
    run_part("country_of_residence", False, "first", tmp_path, monkeypatch)
