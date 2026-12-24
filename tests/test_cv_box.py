"""READY only if the CV is in, or the form has no place for one (arch X6). The AI is not asked."""

import json
from pathlib import Path

import pytest

from hireloop import agent, summary
from hireloop.browser import open_page
from hireloop.runlog import read_run

ROOT = Path(__file__).resolve().parents[1]
URL = "https://boards.greenhouse.io/embed/job_app?for=acme&token=1"
NAME = '<label for="n">Full name*</label><input id="n" required>'


def box(label, ident="f", required=""):
    return f'<label for="{ident}">{label}</label><input type="file" id="{ident}" {required}>'


@pytest.fixture(scope="module")
def page():
    with open_page() as opened:
        yield opened


@pytest.fixture(autouse=True)
def silent_ai(monkeypatch):
    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        if isinstance(sent, dict) and "questions" in sent:
            return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in sent["questions"]]}
        return {"a": [0] * len(sent if isinstance(sent, list) else sent["q"])}

    monkeypatch.setattr(agent.ai, "ask", ask)


def apply(page, tmp_path, *forms, script=""):
    """One run per form on the same site; the last run's end and its closing list."""
    for form in forms:
        body = f"<form>{form}<button>Submit application</button></form><script>{script}</script>"
        page.unroute("**/*")
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, URL, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path=ROOT / "profiles" / "test.json")
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    return end, "\n".join(summary.lines(steps))


FIRST = NAME + box("Resume", "resume")


@pytest.mark.parametrize("label", ["Attach your CV here", "Add file"])
def test_an_optional_box_in_other_words_left_empty_is_never_ready(page, tmp_path, label):
    end, _ = apply(page, tmp_path, FIRST, NAME + box(label, "other"))
    assert end["outcome"] == "needs_person" and not end["success"]["cv_in"]
    assert end["reason"] == f"this form has a place for a file that I left empty: {label}"


def test_a_box_that_holds_the_cv_is_ready(page, tmp_path):
    end, _ = apply(page, tmp_path, FIRST, FIRST)
    assert (end["outcome"], end["reason"]) == ("ready", None) and end["success"]["cv_in"]


def test_a_required_empty_box_in_other_words_needs_the_person(page, tmp_path):
    end, _ = apply(page, tmp_path, FIRST, NAME + box("Attach your CV here*", "other", "required"))
    assert end["outcome"] == "needs_person"


def test_beside_the_box_with_the_cv_another_box_is_only_named(page, tmp_path):
    end, listed = apply(page, tmp_path, FIRST + box("Other papers", "other"))
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert "Other papers" in listed


def test_a_cover_letter_box_alone_is_no_place_for_a_cv_and_the_list_says_so(page, tmp_path):
    for form in (NAME, NAME + box("Cover letter", "cover")):
        end, listed = apply(page, tmp_path, form)
        assert (end["outcome"], end["reason"]) == ("ready", None), form
        assert "This form has no place for a CV" in listed


def test_a_page_that_drops_the_file_is_not_ready(page, tmp_path):
    end, _ = apply(page, tmp_path, NAME.replace('id="n"', 'id="n" onfocus="1"') + box("Resume", "resume"),
                   script="const f = document.getElementById('resume'); f.addEventListener('change', () => "
                          "setTimeout(() => f.value = '', 500));")
    assert end["outcome"] != "ready" and not end["success"]["cv_in"]


def paged(page, tmp_path, first, second, script=""):
    """One run on a two-page form on this PC (the only host where the test person may press Next)."""
    body = (f'<form><div id="one"><p id="step">Step 1 of 2</p>{first}<button type="button" id="next">Next</button></div>'
            f'<div id="two" hidden>{second}<button>Submit application</button></div></form>'
            "<script>document.getElementById('next').addEventListener('click', () => {"
            "document.getElementById('one').hidden = true; document.getElementById('two').hidden = false; });"
            f"{script}</script>")
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=ROOT / "profiles" / "test.json")
    steps = [x for x in read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0] if x["event"] == "step"]
    return end, "\n".join(summary.lines(steps))


EMAIL = '<label for="e">Email*</label><input id="e" required>'


@pytest.mark.parametrize("first,second", [(NAME + box("Resume", "resume"), EMAIL), (NAME, EMAIL + box("Resume", "resume"))],
                         ids=["CV on page 1", "CV on page 2"])
def test_the_cv_counts_on_the_page_where_it_was_put(page, tmp_path, first, second):
    end, _ = paged(page, tmp_path, first, second)
    assert (end["outcome"], end["reason"]) == ("ready", None) and end["success"]["cv_in"]


def test_a_first_page_that_loses_the_file_before_it_is_left_is_not_ready(page, tmp_path):
    end, _ = paged(page, tmp_path, NAME + box("Resume", "resume"), EMAIL,
                   script="const f = document.getElementById('resume'); f.addEventListener('change', () => "
                          "setTimeout(() => f.value = '', 300));")
    assert end["outcome"] != "ready"


def test_an_empty_box_on_a_page_left_behind_is_still_told(page, tmp_path):
    end, _ = paged(page, tmp_path, NAME + box("Add file", "other"), EMAIL)
    assert end["outcome"] == "needs_person" and end["reason"].endswith("I left empty: Add file")


def test_several_pages_without_a_file_box_are_ready_and_said_to_have_none(page, tmp_path):
    end, listed = paged(page, tmp_path, NAME, EMAIL)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert "This form has no place for a CV" in listed


@pytest.mark.parametrize("first,second", [(NAME + box("cv", "Resume/CV"), EMAIL), (NAME, EMAIL + box("cv", "Resume/CV"))],
                         ids=["left page", "last page"])
def test_the_card_names_the_cv_that_was_seen(page, tmp_path, first, second):
    """qa1: with the CV on page 1 every ready card said the form had no place for one."""
    end, listed = paged(page, tmp_path, first, second)
    assert end["outcome"] == "ready", end["reason"]
    assert "Your CV is in (resume.pdf)." in listed and "no place for a CV" not in listed


def test_no_box_on_any_page_is_said_as_that(page, tmp_path):
    _, listed = paged(page, tmp_path, NAME, EMAIL)
    assert "This form has no place for a CV" in listed and "Your CV is in" not in listed


def test_a_box_that_lost_the_file_is_an_empty_place_not_a_missing_one(page, tmp_path):
    drop = ("document.querySelector('[type=file]').addEventListener('change',"
            " e => setTimeout(() => e.target.value = '', 700));")
    end, listed = paged(page, tmp_path, NAME + box("cv", "Resume/CV"), EMAIL, drop)
    assert end["outcome"] != "ready" and end["success"]["cv_in"] is False, end["reason"]
    assert "This form has a place for a CV and it is empty" in listed and "no place for a CV" not in listed
