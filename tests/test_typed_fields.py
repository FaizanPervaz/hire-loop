"""The operator's first use: "Pakistani" was refused. What a person naturally types is taken, and a refusal says what
is wanted, with an example that is itself taken."""

import re

import pytest

from hireloop import countries, fields
from hireloop.app import home, server, valid


def stored(path, value):
    profile = home.apply(home.new_profile(True), {path: value})
    return home.values(profile)[path]


@pytest.mark.parametrize("typed, codes", [
    (["Pakistani"], ["PK"]), (["indian"], ["IN"]), (["BRITISH"], ["GB"]), (["Emirati"], ["AE"]),
    (["Pakistani citizen"], ["PK"]), (["citizen of Pakistan"], ["PK"]), (["Pakistani, British"], ["PK", "GB"]),
    (["Pakistani / British"], ["PK", "GB"]), (["Pakistan and United Kingdom"], ["PK", "GB"]),
    (["American", "Canadian"], ["US", "CA"]), (["Antigua and Barbuda"], ["AG"]), (["Bosnia and Herzegovina"], ["BA"]),
    (["South African"], ["ZA"]), (["New Zealander"], ["NZ"]), (["Filipino"], ["PH"]), (["Dutch"], ["NL"]),
    (["Swiss; Irish"], ["CH", "IE"]), (["PK, pk, Pakistan"], ["PK"]),
])
def test_citizenship_takes_what_people_type(typed, codes):
    assert stored("facts.citizenship", typed) == codes


def test_the_country_of_residence_takes_a_nationality_too():
    assert stored("facts.country_of_residence", "Pakistani") == "PK" and valid.country("british") == "GB"


@pytest.mark.parametrize("word", ["Congolese", "Dominican", "Korean", "Guinean"])
def test_a_word_of_two_countries_is_asked_back_with_both_names(word):
    with pytest.raises(home.Refused) as refused:
        stored("facts.citizenship", [word])
    named = [countries.country_name(code) for code in countries.of_nationality(word)]
    assert len(named) > 1 and all(name in str(refused.value) for name in named)


def test_every_country_has_a_nationality_word():
    listed = {code for codes in countries.NATIONALITIES.values() for code in codes}
    assert countries.CODES - listed == set()


def test_commas_work_like_lines_where_a_comma_is_no_part_of_an_entry():
    assert stored("facts.languages", ["English, Urdu; Punjabi"]) == ["English", "Urdu", "Punjabi"]
    assert stored("facts.languages", ["English (native, spoken), Urdu"]) == ["English (native, spoken)", "Urdu"]
    assert [s["name"] for s in stored("skills", ["Python, C/C++, CI/CD"])] == ["Python", "C/C++", "CI/CD"]
    for path in ("facts.work_location", "facts.prior_employers"):
        assert stored(path, ["London, United Kingdom"]) == ["London, United Kingdom"]


# Something each field must refuse: what the screen could send for it.
def bad(entry):
    if entry.control in ("list", "many_of", "countries"):
        return [""]
    if entry.control == "slider_range":
        return {"min": 5, "max": 1}
    if entry.path in ("facts.email", "facts.phone", "facts.linkedin", "facts.github", "facts.website",
                      "facts.country_of_residence") or entry.control in ("yes_no", "number", "one_of"):
        return "?? nonsense"
    return "x" * 20000


def as_sent(entry, shown):
    """The example as the screen would send it."""
    if entry.control in ("list", "countries", "many_of"):
        return [shown]
    if entry.control == "yes_no":
        return {"Yes": True, "No": False}[shown]
    if entry.control == "slider_range":
        low, high, currency, period = re.fullmatch(r"(\d+) to (\d+) (\w+) per (\w+)", shown).groups()
        return {"min": int(low), "max": int(high), "currency": currency, "period": period}
    return shown


@pytest.mark.parametrize("entry", [e for e in fields.ENTRIES if e.path != "facts.resume"], ids=lambda entry: entry.path)
def test_every_refusal_says_what_is_wanted_with_an_example_that_is_taken(entry):
    path = entry.path.replace("{country}", "US")
    with pytest.raises(home.Refused) as refused:
        home.apply(home.new_profile(True), {path: bad(entry)})
    said = str(refused.value)
    sentence = entry.label.replace("{country}", "that country").replace(": {list}", " listed")
    assert sentence in said and "For example: " in said and "not a valid" not in said and "nonsense" not in said
    home.apply(home.new_profile(True), {path: as_sent(entry, said.split("For example: ")[1])})


# A number box of the browser gives nothing at all for "5 years": it read as not answered, without a word.
def test_a_number_box_never_drops_what_was_typed_without_a_word():
    screen = (server.STATIC / "app.js").read_text(encoding="utf-8")
    assert 'type: c === "number"' not in screen and 'inputMode: c === "number" ? "numeric"' in screen


@pytest.mark.parametrize("path, typed, kept", [
    ("facts.years_experience", "5 years", "5"), ("facts.years_experience", "5yrs", "5"),
    ("facts.years_experience", "1 Year", "1"), ("facts.onsite_days_per_week_max", "2 days", "2"),
    ("facts.onsite_days_per_week_max", "3 days a week", "3"), ("facts.graduation_year", "2021.", "2021"),
])
def test_a_number_with_its_own_unit_is_that_number(path, typed, kept):
    assert stored(path, typed) == kept


@pytest.mark.parametrize("path, typed", [
    ("facts.years_experience", "5+"), ("facts.years_experience", "5 months"), ("facts.years_experience", "3.5"),
    ("facts.years_experience", "five"), ("facts.onsite_days_per_week_max", "2-3"),
    ("facts.onsite_days_per_week_max", "2 years"), ("facts.graduation_year", "2021 years"),
])
def test_anything_else_is_refused_in_words(path, typed):
    with pytest.raises(home.Refused, match="For example: "):
        stored(path, typed)
