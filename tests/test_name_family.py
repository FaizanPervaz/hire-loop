"""A name question gets that part of the name or nothing: never another part."""

from pathlib import Path

import pytest

from hireloop.meanings import UNKNOWN, guard, understand
from hireloop.profile import load
from hireloop.text import normalise
from hireloop.types import Field, Job, Meaning

ME = load(Path(__file__).resolve().parents[1] / "profiles" / "test.json")
JOB = Job("u", "greenhouse", "acme", "1", "US", "Acme")
LONG = ("[Optional] Preferred Full Name (The name that you would like to be referred to as. Please input your legal "
        "name in the first and last name fields above.)")


def field(label):
    return Field(key=normalise(label, "acme"), label=label, control="text")


def answer(label):
    meaning = understand(field(label), "acme")
    return None if meaning == UNKNOWN else ME.answer(meaning, JOB, label).text


@pytest.mark.parametrize("label,expected", [
    ("Preferred Name", "Jordan"), ("Preferred First Name", "Jordan"), ("What is your preferred name?", "Jordan"),
    ("Preferred Last Name", "Sample"), ("Preferred Full Name", "Jordan Sample"), (LONG, "Jordan Sample"),
    ("Legal First Name", "Jordan"), ("Legal Last Name", "Sample"), ("Legal Name", "Jordan Sample"),
    ("Middle Name", None), ("Preferred Middle Name", None), ("Maiden Name", None), ("Former Name", None),
    ("Previous Last Name", None), ("Legal Name (if different than above)", None),
])
def test_the_answer_is_the_part_of_the_name_asked_for(label, expected):
    assert answer(label) == expected


@pytest.mark.parametrize("label,wrong", [
    ("Last Name", "first_name"), ("Family name", "preferred_name"), ("First Name", "last_name"),
    ("Given name", "full_name"), ("Middle Name", "first_name"), ("Middle Name", "preferred_name"),
    ("Middle Name", "full_name"), ("Maiden name", "last_name"), ("Former name", "full_name"),
    ("Surname at birth", "last_name"), ("Full Name", "first_name"),
])
def test_an_ai_or_saved_reading_of_another_part_is_refused(label, wrong):
    reading = guard(field(label), Meaning(wrong))
    # "Family name" read as a preferred name is answered with the family name, which is right.
    assert reading == UNKNOWN or ME.answer(reading, JOB, label).text == "Sample" and "amily" in label


@pytest.mark.parametrize("label,right", [
    ("Your first and last name", "full_name"), ("Name (First and Last)", "full_name"), ("Surname", "last_name"),
])
def test_the_right_reading_still_passes(label, right):
    assert guard(field(label), Meaning(right)).meaning == right
