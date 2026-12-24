"""The one list of profile fields."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from hireloop import fields
from hireloop.meanings import KINDS
from hireloop.profile import MissingFact, load
from hireloop.types import Job, Meaning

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
    # The frozen test profile keeps two yes-or-no facts that real profiles hold as lists.
    assert held - set(paths) == {"facts.prior_employment", "facts.prior_interview"}


ME = load(ROOT / "profiles" / "test.json")


def asked(company, name, **facts):
    me = replace(ME, facts={k: v for k, v in ME.facts.items() if k not in ("prior_employment", "prior_interview")}
                 | facts)
    job = Job("u", "greenhouse", company.lower(), "1", "US", company)
    found = me.answer(Meaning(name, None, "past", "positive", "this"), job)
    return None if isinstance(found, MissingFact) else found.canonical


@pytest.mark.parametrize("name,listed", [("prior_employment", "prior_employers"),
                                         ("prior_interview", "interviewed_companies")])
def test_one_employer_is_looked_up_and_never_denied_by_default(name, listed):
    held = {listed: ["Northwind Example Labs", "Acme, Inc."]}
    complete = held | {f"{listed}_complete": True}
    assert asked("Acme", name, **held) == "yes"
    assert asked("Globex", name, **held) is None, "the list may not be complete"
    assert asked("Globex", name, **complete) == "no"
    assert asked("Northwind", name, **complete) is None, "part of a listed name: not certain either way"
    assert asked("Globex", name) is None


def test_the_fields_name_lists_and_no_single_yes_or_no():
    paths = fields.by_path()
    for path in ("facts.prior_employers", "facts.interviewed_companies", "facts.relative_companies"):
        assert paths[path].control == "list" and paths[path + "_complete"].control == "yes_no"
    assert not {"facts.prior_employment", "facts.prior_interview", "facts.conflict_of_interest"} & set(paths)
    assert paths["facts.prior_employers"].from_cv and not paths["facts.relative_companies"].from_cv


def test_a_list_confirmed_complete_and_left_empty_means_none():
    assert asked("Globex", "prior_employment", prior_employers_complete=True) == "no"
    assert asked("Globex", "prior_employment", prior_employers_complete=False) is None
