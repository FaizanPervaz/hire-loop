"""The gate through the started app (app_gate.py): phone, the first company."""

from tests.app_gate import run_part


def test_phone_first_company(tmp_path, monkeypatch):
    run_part("phone_country", False, "first", tmp_path, monkeypatch)
