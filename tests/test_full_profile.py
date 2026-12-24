"""The full test profile: the person of CV A, every field answered as a person would, loaded by the app's own code."""

import json
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "tests" / "data" / "profiles" / "full.json"
CV_A = json.loads((ROOT / "tests" / "data" / "cvs" / "cv-a-complete.json").read_text(encoding="utf-8"))

home = pytest.importorskip("hireloop.app.home", reason="needs hireloop/app from ini-51r.43-app")
fields = pytest.importorskip("hireloop.fields", reason="needs hireloop/fields.py from ini-51r.43-cv")

# Lists cannot hold "none" (the app refuses an empty list), so these two stay unanswered on purpose.
UNANSWERABLE = {"facts.interviewed_companies", "facts.relative_companies"}
VOLUNTARY_LEFT_TO_DECLINE = {"facts.gender", "facts.race_ethnicity", "facts.veteran_status", "facts.disability_status"}
RESUME_SET_BY_UPLOAD = {"facts.resume"}


def _saved_and_loaded():
    data = json.loads(PROFILE.read_text(encoding="utf-8"))
    folder = Path(tempfile.mkdtemp())
    home.save_profile(folder, data)
    return home.load_profile(folder)


def test_the_profile_loads_through_the_app_code_unchanged():
    loaded = _saved_and_loaded()
    assert loaded == json.loads(PROFILE.read_text(encoding="utf-8"))
    assert loaded["fictional"] is True


def test_every_fact_of_cv_a_is_on_the_profile_and_none_is_asked_again():
    values = home.values(_saved_and_loaded())
    for key in ("first_name", "last_name", "email", "phone", "city", "linkedin", "github", "website",
                "current_company", "current_title", "school"):
        assert f"facts.{key}" in values, key
    assert values["facts.email"] == CV_A["email"]
    assert values["facts.phone"] == CV_A["phone"]
    assert values["facts.linkedin"] == CV_A["links"]["linkedin"]
    assert values["facts.current_company"] == CV_A["experience"][0]["employer"]
    assert values["facts.school"] == CV_A["education"][0]["school"]


def test_only_the_fields_the_profile_cannot_hold_are_asked():
    # Only the end of a job the person has left, which full.json does not give yet. A company list
    # confirmed complete and empty is answered.
    assert home.missing(_saved_and_loaded()) == ["facts.current_end_month", "facts.current_end_year"]


def test_every_field_is_answered_or_named_as_left_out():
    values = home.values(_saved_and_loaded())
    for entry in fields.ENTRIES:
        if "{country}" in entry.path:
            paths = {entry.path.replace("{country}", "US")}
        else:
            paths = {entry.path}
        for path in paths:
            if path.startswith("facts.current_end_"):  # full.json does not give the end date yet
                continue
            if path in RESUME_SET_BY_UPLOAD or path in VOLUNTARY_LEFT_TO_DECLINE or path in UNANSWERABLE:
                continue
            assert path in values, path


def test_voluntary_questions_are_declined_as_one_choice():
    values = home.values(_saved_and_loaded())
    assert values["facts.decline_voluntary"] is True
    assert not any(path in values for path in VOLUNTARY_LEFT_TO_DECLINE)


def test_nothing_is_given_for_other_countries():
    assert set(_saved_and_loaded()["work_status"]) == {"US"}


def test_the_resume_is_the_cv_a_file_and_exists():
    resume = json.loads(PROFILE.read_text(encoding="utf-8"))["facts"]["resume"]
    assert resume == "tests/data/cvs/cv-a-complete.pdf"
    assert (ROOT / resume).read_bytes().startswith(b"%PDF")


def test_every_answer_the_app_saved_arrives_in_the_run():
    """One loader: nothing the app saves is dropped on the way to the agent."""
    import json
    from pathlib import Path

    from hireloop import profile
    from hireloop.app import home

    path = Path(__file__).parent / "data" / "profiles" / "full.json"
    saved = home.values(json.loads(path.read_text(encoding="utf-8")))
    loaded = profile.load(path)
    for name, value in saved.items():
        group, _, rest = name.partition(".")
        if group == "facts":
            assert loaded.facts.get(rest) not in (None, ""), name
        elif group == "consents":
            assert loaded.consents.get(rest) == value, name
        elif group == "work_status":
            country, field = rest.split(".")
            assert loaded.work_status[country][field] == value, name
        else:
            assert [s["name"] for s in loaded.skills] == [s["name"] for s in value], name
