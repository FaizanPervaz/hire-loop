"""The CI matrix covers every test file exactly once: a file in no group would never run in CI."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import test_groups  # noqa: E402


def _on_disk():
    return sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("test_*.py"))


def test_every_test_file_is_in_exactly_one_group():
    listed = [f for files in test_groups.GROUPS.values() for f in files]
    assert sorted({f for f in listed if listed.count(f) > 1}) == []
    assert sorted(set(_on_disk()) - set(listed)) == []


def test_every_listed_file_exists():
    listed = {f for files in test_groups.GROUPS.values() for f in files}
    assert sorted(listed - set(_on_disk())) == []


def test_no_group_is_empty():
    assert all(files for files in test_groups.GROUPS.values())
