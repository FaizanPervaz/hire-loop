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
