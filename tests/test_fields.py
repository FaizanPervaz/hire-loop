"""The one list of profile fields."""

import json
from pathlib import Path

from hireloop import fields
from hireloop.meanings import KINDS

ROOT = Path(__file__).resolve().parents[1]


def test_only_ordinary_fields_may_come_from_a_cv():
    for entry in fields.ENTRIES:
        assert entry.group in fields.GROUPS and entry.control in fields.CONTROLS, entry.path
        assert entry.group == "ordinary" or not entry.from_cv, entry.path
        if any(KINDS[m] in ("legal", "consent", "demographic") for m in entry.meanings):
            assert not entry.from_cv, entry.path


def test_every_meaning_has_a_field_or_a_reason():
    covered = {m for entry in fields.ENTRIES for m in entry.meanings}
    assert covered <= set(KINDS)
    assert set(KINDS) - covered == set(fields.NO_FIELD)
    assert all(fields.NO_FIELD.values())


def test_the_paths_are_unique_and_cover_the_test_profile():
    profile = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    paths = [entry.path for entry in fields.ENTRIES]
    assert len(paths) == len(set(paths))
    held = {f"facts.{n}" for n in profile["facts"]} | {f"consents.{n}" for n in profile["consents"]} | {"skills"}
    held |= {f"work_status.{{country}}.{n}" for status in profile["work_status"].values() for n in status}
    assert held - set(paths) == set()
