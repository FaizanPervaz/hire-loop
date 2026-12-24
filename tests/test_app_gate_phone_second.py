"""The gate through the started app (app_gate.py): phone, the second company."""

from tests.app_gate import run_part


def test_phone_second_company(tmp_path, monkeypatch):
    run_part("phone_country", False, "second", tmp_path, monkeypatch)
