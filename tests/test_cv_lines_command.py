"""The CV lines of a counted run are made once per CV, before the pairs, by the app's own function (arch)."""

import hashlib
import json
from pathlib import Path

import pytest

from experiments import cv_lines
from hireloop import cvlines

ROOT = Path(__file__).resolve().parent.parent


def test_it_makes_the_lines_once_and_prints_what_they_cost_and_their_seal(tmp_path, monkeypatch, capsys):
    calls = []

    def ask(**call):
        calls.append(call["purpose"])
        call["log"].write("ai_call", purpose="cv", input_tokens=900, cache_read_tokens=0, cache_write_tokens=0,
                          output_tokens=100, tokens_known=True, list_cost_usd=0.01)
        return {"lines": [{"n": n, "kind": "job", "not_done": False} for n, _ in json.loads(call["prompt"])]}

    monkeypatch.setattr(cvlines.ai, "ask", ask)
    monkeypatch.setattr(cvlines.cv, "text", lambda path: "Built the booking site at Northwind")
    pdf = tmp_path / "my.pdf"
    pdf.write_bytes(b"%PDF invented")
    folder = tmp_path / "once"
    argv = [str(folder), "--cv", str(pdf), "--profile", str(ROOT / "profiles" / "test.json")]
    assert cv_lines.main(argv) == 0
    said, made = capsys.readouterr().out, folder / cvlines.FILE
    assert "1000 tokens" in said and hashlib.sha256(made.read_bytes()).hexdigest() in said
    assert cvlines.stored(folder) and list((folder / "cv-runs").glob("*.jsonl")) and calls == ["cv"]
    with pytest.raises(SystemExit):  # never over lines already sealed
        cv_lines.main(argv)
