"""The person at the terminal (systemdesign §12)."""

import json

import pytest

from hireloop.person import Person
from hireloop.types import IN_BROWSER, Field, Meaning, Option, Question

CUSTOM = Meaning("custom")


def field(label="Which editor do you use?", options=(), help="", control="text", complete=True):
    return Field(key=label.lower(), label=label, control=control, help=help, required=True,
                 options=tuple(Option(o) for o in options), options_complete=complete)


def person(tmp_path, *typed, said=None):
    profile = tmp_path / "test.json"
    profile.write_text(json.dumps({"id": "test"}), encoding="utf-8")
    lines = iter(typed)
    return Person(profile, ask_line=lambda prompt: next(lines), say=(said if said is not None else []).append)


@pytest.mark.parametrize("typed, expected", [
    (("2",), Option("Emacs")), (("",), None), (("b",), IN_BROWSER), (("Emacs", "9", "1"), Option("Vim")),
])
def test_an_offered_list_takes_only_its_numbers(tmp_path, typed, expected):
    [reply] = person(tmp_path, *typed).ask([Question(field(options=("Vim", "Emacs")), "no answer", True)])
    assert reply == expected


def test_a_cut_list_takes_one_exact_option(tmp_path):
    f = field(options=("Norway", "Nepal"), complete=False)
    assert person(tmp_path, "norw", "Nepal").ask([Question(f, "no answer", False)]) == [Option("Nepal")]


def test_text_checkbox_file_and_no_terminal(tmp_path):
    def closed(prompt):
        raise EOFError

    assert person(tmp_path, "Vim").ask([Question(field(), "w", True)]) == ["Vim"]
    assert person(tmp_path, "no", "y").ask([Question(field(control="checkbox"), "w", False)]) == ["yes"]
    assert person(tmp_path, "cv.pdf", "b").ask([Question(field(control="file"), "w", False)]) == [IN_BROWSER]
    nobody = person(tmp_path)
    nobody.ask_line = closed
    assert nobody.ask([Question(field(), "w", True)]) == [None]


def test_page_text_cannot_steer_the_terminal(tmp_path):
    said = []
    person(tmp_path, "", said=said).ask([Question(field("Name\x1b[2J?", help="a\x07b"), "w", False, ("US: yes",))])
    assert "\x1b" not in "".join(said) and "\x07" not in "".join(said)
    assert any("US: yes" in line for line in said)


def test_a_saved_answer_is_for_the_same_wording_company_and_options(tmp_path):
    first = person(tmp_path)
    first.save(field(), "acme", "Vim")
    again = person(tmp_path)
    assert again.saved(field(), "acme") == "Vim"
    assert again.saved(field(), "globex") is None
    assert again.saved(field(options=("Emacs",)), "acme") is None
    assert again.saved(field("Which shell do you use?"), "acme") is None
    assert json.loads((tmp_path / "test.answers.json").read_text(encoding="utf-8"))["profile_id"] == "test"
    assert json.loads((tmp_path / "test.json").read_text(encoding="utf-8")) == {"id": "test"}


@pytest.mark.parametrize("label", [
    "Are you authorized to work here?", "Will you need a visa?", "Do you agree to the terms?", "Your gender",
    "Do you have relatives at Acme?", "Have you been convicted of a crime?", "Do you hold a clearance?",
    "Did you use AI to apply?", "Do you have any health conditions?", "If yes, which one?",
    "Why this role?", "Can you work from our office?", "What salary do you expect?",
])
def test_a_sensitive_or_pointing_wording_is_never_saved_or_reused(tmp_path, label):
    p = person(tmp_path)
    assert not p.may_save(field(label), CUSTOM)
    p.save(field(label), "acme", "yes")
    assert not (tmp_path / "test.answers.json").exists()
    p.answers[f"{field(label).key}|acme"] = "yes"  # a file edited by hand
    assert p.saved(field(label), "acme") is None


@pytest.mark.parametrize("meaning, ok", [
    (CUSTOM, True), (Meaning("unknown"), True), (Meaning("why_company"), True),
    (Meaning("needs_sponsorship"), False), (Meaning("gender"), False), (Meaning("current_company"), False), (None, False),
])
def test_only_custom_unknown_and_essay_meanings_are_saved(tmp_path, meaning, ok):
    assert person(tmp_path).may_save(field(), meaning) is ok


@pytest.mark.parametrize("content", [
    "{", "[]", '{"schema": 2, "profile_id": "test", "answers": {}}',
    '{"schema": 1, "profile_id": "other", "answers": {}}', '{"schema": 1, "profile_id": "test", "answers": {"a": 1}}',
])
def test_a_damaged_or_foreign_file_is_refused_and_left_alone(tmp_path, content):
    (tmp_path / "test.answers.json").write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        person(tmp_path)
    assert (tmp_path / "test.answers.json").read_text(encoding="utf-8") == content


def test_review_and_waiting_return_on_enter(tmp_path):
    said = []
    p = person(tmp_path, "", "", said=said)
    p.wait_in_browser([Question(field(), "w", False)])
    p.review(["Filled:", "  Name: Jordan"])
    assert "  - Which editor do you use?" in said and "  Name: Jordan" in said


@pytest.mark.parametrize("why, said", [
    ("no answer for required unknown question", "I could not find this in your profile"),
    ("no answer for required legal question", "This is a legal question, so only you can answer"),
    ("could not fill", "I could not fill this in myself"),
])
def test_why_you_are_asked_is_said_plainly_under_the_job(tmp_path, why, said):
    shown = []
    p = person(tmp_path, "", said=shown)
    p.about("Engineer at Acme, Berlin")
    p.ask([Question(field(), why, False)])
    assert f"  Why you are asked: {said}" in shown and "\nThe job: Engineer at Acme, Berlin" in shown


@pytest.mark.parametrize("typed, changed", [(("",), set()), (("2",), {1}), (("7", "x", "1, 2"), {0, 1})])
def test_saved_answers_are_shown_and_can_be_changed_by_number(tmp_path, typed, changed):
    said = []
    assert person(tmp_path, *typed, said=said).confirm_saved([("Editor?", "Vim"), ("Shell?", "zsh")]) == changed
    assert "  1. Editor?: Vim (saved from last time)" in said


def test_ctrl_c_is_not_taken_as_an_empty_answer(tmp_path, monkeypatch):
    from hireloop import person as module

    def windows_ctrl_c(prompt):
        raise EOFError

    def interrupt_arrives(seconds):
        raise KeyboardInterrupt

    p = person(tmp_path)
    p.ask_line = windows_ctrl_c
    monkeypatch.setattr(module.time, "sleep", interrupt_arrives)
    with pytest.raises(KeyboardInterrupt):
        p.ask([Question(field(), "w", True)])


def test_nul_is_not_a_terminal():
    import os

    from hireloop.person import at_terminal

    with open(os.devnull) as nothing:
        assert not at_terminal(nothing)


def test_a_search_box_shows_matches_and_takes_a_number(tmp_path):
    said, asked = [], []
    p = person(tmp_path, "zzz", "uni", "2", said=said)

    def matches(question, typed):
        asked.append(typed)
        return [] if typed == "zzz" else [f"University {n}" for n in range(14)]

    p.matches = matches
    f = field("School", control="combobox", complete=False)
    assert p.ask([Question(f, "no answer", False)]) == [Option("University 1")]
    assert asked == ["zzz", "uni"] and "  Nothing matches." in said and "  10. University 9" in said
    assert not any("11." in line for line in said)


def test_a_typed_answer_is_saved_for_an_ordinary_question_and_not_for_a_legal_one(tmp_path):
    """The crash of person.py:91: the list of savable kinds had moved away from under it."""
    p = person(tmp_path)
    ordinary, legal = field("Which zorp shift do you like?"), field("Are you legally authorized to zorp?")
    for question, meaning in ((ordinary, CUSTOM), (legal, Meaning("work_authorized", "US", "now", "positive"))):
        if p.may_save(question, meaning):
            p.save(question, "acme", "the early one")
    again = person(tmp_path)
    assert again.saved(ordinary, "acme") == "the early one" and again.saved(legal, "acme") is None
