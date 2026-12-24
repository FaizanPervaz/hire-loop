"""A closing statement says no more than its sentence (arch T1 and T2 on ini-51r.46)."""

import pytest

from hireloop import profile as profiles
from hireloop.app import home, server
from hireloop.types import Job, Meaning

FOUR = "Are you a citizen or resident of Cuba, Iran, North Korea or Syria?"
MORE = "Are you a citizen or resident of Cuba, Iran, North Korea, Syria, Russia or Belarus?"
REGION = "Are you a national of Cuba, Iran, North Korea, Syria or the Crimea, Donetsk or Luhansk regions?"
UNDER = "Are you a citizen of any country under US sanctions or embargo?"


def answered(tmp_path, question, **facts):
    folder = home.resolve(str(tmp_path / "home"))
    home.save_profile(folder, home.apply(home.new_profile(True), {f"facts.{k}": v for k, v in facts.items()}))
    job = Job(url="x", site_type="greenhouse", company="acme", job_id="1", country="US", company_name="Acme",
              wording_name="Acme")
    found = profiles.load(folder / "profile.json").answer(Meaning("sanctioned_country", polarity="positive"), job,
                                                          question)
    return getattr(found, "canonical", None)


@pytest.mark.parametrize("question,facts,said", [
    (FOUR, {"sanctioned_country": False, "citizenship": ["RU"]}, "no"),          # exactly the sentence
    (MORE, {"sanctioned_country": False, "citizenship": ["RU"], "country_of_residence": "PK"}, "yes"),
    (MORE, {"sanctioned_country": False, "citizenship": ["PK"], "country_of_residence": "BY"}, "yes"),
    (MORE, {"sanctioned_country": False, "citizenship": ["PK"], "country_of_residence": "PK"}, "no"),
    (MORE, {"sanctioned_country": False, "citizenship": ["PK"]}, None),          # residence not given
    (MORE, {"sanctioned_country": False, "country_of_residence": "PK"}, None),   # citizenship not given
    (REGION, {"sanctioned_country": False, "citizenship": ["PK"], "country_of_residence": "PK"}, None),
    (UNDER, {"sanctioned_country": False, "citizenship": ["PK"], "country_of_residence": "PK"}, None),
])
def test_a_no_about_four_countries_does_not_answer_a_question_that_names_more(tmp_path, question, facts, said):
    assert answered(tmp_path, question, **facts) == said


def saved(app):
    return home.values(home.load_profile(app.folder))


def closed(app):
    app.put_profile({"facts.prior_employers": ["Acme"], "facts.prior_employers_complete": True,
                     "facts.cv_is_complete": True, "facts.relative_companies_complete": True})


@pytest.fixture
def app(tmp_path, monkeypatch):
    made = server.App(home.resolve(str(tmp_path / "home")), True)
    monkeypatch.setattr(server.App, "_read_cv", lambda self: None)
    return made


def test_a_new_cv_takes_the_closing_statements_about_it_back(app):
    app.upload(b"%PDF one")
    closed(app)
    app.cv = app.cv | {"state": "done"}
    app.upload(b"%PDF one")  # the same file again changes nothing
    assert saved(app)["facts.cv_is_complete"] is True and saved(app)["facts.prior_employers_complete"] is True
    app.cv = app.cv | {"state": "done"}
    app.upload(b"%PDF two")
    now = saved(app)
    assert "facts.cv_is_complete" not in now and "facts.prior_employers_complete" not in now
    assert now["facts.relative_companies_complete"] is True  # not about the CV
    assert home.load_profile(app.folder)["origin"]["facts.cv_is_complete"] == {"from": "cv changed"}


def test_a_list_changed_from_the_cv_is_asked_again_a_typed_one_is_not(app):
    closed(app)
    app.put_profile({"facts.prior_employers": ["Acme", "Gamma"]})  # typed: the sentence changes before their eyes
    assert saved(app)["facts.prior_employers_complete"] is True
    app.cv = app.cv | {"found": [{"path": "facts.prior_employers", "value": ["Acme", "Beta"], "quote": "Beta"}]}
    app.put_profile({"facts.prior_employers": ["Acme", "Beta"]})
    assert "facts.prior_employers_complete" not in saved(app)


IN_IRAN = {"sanctioned_country": True, "citizenship": ["PK"], "country_of_residence": "IR"}
FROM_IRAN = {"sanctioned_country": True, "citizenship": ["IR"], "country_of_residence": "DE"}
ALL = "Cuba, Iran, North Korea or Syria"


@pytest.mark.parametrize("facts,question,said", [
    (IN_IRAN, f"Are you a citizen of {ALL}?", "no"), (IN_IRAN, f"Are you a resident of {ALL}?", "yes"),
    (IN_IRAN, f"Are you a citizen or resident of {ALL}?", "yes"), (IN_IRAN, "Are you a citizen of Iran?", "no"),
    (IN_IRAN, "Are you located in Iran?", "yes"),
    (FROM_IRAN, f"Are you a citizen of {ALL}?", "yes"), (FROM_IRAN, f"Are you a resident of {ALL}?", "no"),
    (FROM_IRAN, "Are you located in Iran?", "no"), (FROM_IRAN, "Are you a citizen of Iran?", "yes"),
    (FROM_IRAN, f"Are you from {ALL}?", None),  # neither citizen nor resident
])
def test_a_citizen_is_not_taken_for_a_resident(tmp_path, facts, question, said):
    assert answered(tmp_path, question, **facts) == said


def test_the_first_save_after_a_cv_keeps_what_was_just_stated(app):
    """qa1 on cb0b072: every value from the CV counted as a change, and both statements were thrown away."""
    app.cv = app.cv | {"found": [{"path": "facts.prior_employers", "value": ["Acme"], "quote": "Acme"}]}
    app.put_profile({"facts.prior_employers": ["Acme"], "facts.prior_employers_complete": True,
                     "facts.cv_is_complete": True})
    assert saved(app)["facts.cv_is_complete"] is True and saved(app)["facts.prior_employers_complete"] is True
