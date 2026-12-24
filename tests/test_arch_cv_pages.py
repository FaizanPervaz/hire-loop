"""arch: is the CV known to be in, or only not known to be missing? Forms of two pages (qa1's false note)."""

import pytest

from tests.test_cv_box import EMAIL, NAME, box, page, paged, silent_ai  # noqa: F401

NOTE = "This form has no place for a CV"
CV = NAME + box("Resume", "resume")
FILE = "const f = document.getElementById('resume');"


def test_a_cv_on_page_one_is_known_at_the_end(page, tmp_path):
    end, listed = paged(page, tmp_path, CV, EMAIL)
    assert end["outcome"] == "ready" and NOTE not in listed


def test_another_empty_box_beside_the_cv_on_page_one_is_only_named(page, tmp_path):
    """The same on one page is ready (test_cv_box)."""
    end, listed = paged(page, tmp_path, CV + box("Other papers", "other"), EMAIL)
    assert (end["outcome"], end["reason"]) == ("ready", None) and "Other papers" in listed


EMPTY = {
    "optional box": (NAME + box("Add file", "other"), ""),
    "required box": (NAME + box("Add file*", "other", "required"), ""),
    "emptied at once": (CV, FILE + "f.addEventListener('change', () => { f.value = ''; });"),
    "emptied after 300 ms": (CV, FILE + "f.addEventListener('change', () => setTimeout(() => { f.value = ''; }, 300));"),
    "emptied when another box is filled": (box("Resume", "resume") + NAME, FILE + "document.getElementById('n').addEventListener('input', () => { f.value = ''; });"),
    "box replaced by an empty one": (CV, FILE + "f.addEventListener('change', () => setTimeout(() => { f.outerHTML = '<input type=\"file\" id=\"resume\">'; }, 200));"),
    "box taken away with the file": (CV, FILE + "f.addEventListener('change', () => setTimeout(() => { f.remove(); }, 200));"),
}


@pytest.mark.parametrize("case", sorted(EMPTY))
def test_a_page_one_without_the_cv_is_never_ready(page, tmp_path, case):
    first, script = EMPTY[case]
    end, _ = paged(page, tmp_path, first, EMAIL, script=script)
    assert end["outcome"] != "ready", end["reason"]


def test_a_cover_letter_box_on_page_one_and_no_cv_box(page, tmp_path):
    end, listed = paged(page, tmp_path, NAME + box("Cover letter", "cover"), EMAIL)
    assert end["outcome"] == "ready" and NOTE in listed
