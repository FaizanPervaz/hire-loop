"""The changeable local form, read and filled with the real reader and control layer."""

import threading

import pytest

from experiments.local_form import AUTHORIZED, CHANGES, HEARD, NONCOMPETE, PATH, build
from experiments.local_form.__main__ import make_server
from hireloop.browser import open_page
from hireloop.controls import Controls, SubmitRefused
from hireloop.reader import read_fields


@pytest.fixture(scope="module")
def page():
    with open_page() as page:
        yield page


@pytest.fixture
def visit(page):
    servers = []

    def go(*changes):
        server = make_server(changes, port=0)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page.goto(f"http://127.0.0.1:{server.server_port}{PATH}")
        return {field.label.rstrip("*"): field for field in read_fields(page, "Airbnb")}

    yield go
    for server in servers:
        server.shutdown()
        server.server_close()


def at(ident):
    return [{"by": "id", "value": ident}]


def test_the_reader_finds_every_field_of_the_unchanged_copy(visit, page):
    fields = visit()
    expected = build()[0]
    assert list(fields) == [f["label"] for f in expected]
    assert [f.control for f in fields.values()] == [f["control"] for f in expected]
    assert [f.required for f in fields.values()] == [f["required"] for f in expected]
    assert "LOCAL COPY" in page.inner_text("h1")


def test_its_controls_fill_and_read_back_and_submit_is_refused(visit, page):
    visit()
    controls = Controls(page, timeout_ms=2000)
    controls.set_value(at("first_name"), "Jordan")
    controls.open_then_pick(at(AUTHORIZED), "Yes")
    assert controls.read("text", at("first_name")) == "Jordan"
    assert controls.read("combobox", at(AUTHORIZED)).startswith("Yes, I am currently")
    with pytest.raises(SubmitRefused):
        controls.click(page.get_by_role("button", name="Submit application"))


def test_rename_and_move_and_new_control(visit):
    plain = list(visit())
    renamed = visit("rename-id")
    assert list(renamed) == plain
    assert "q_work_permit" in [loc.value for f in renamed.values() for loc in f.locators]
    assert list(visit("move"))[0].startswith("Are you legally authorized")
    label = next(f["label"] for f in build()[0] if f["id"] == NONCOMPETE)
    assert visit("control")[label].control == "radio"


def test_extra_page_shows_its_fields_only_after_next(visit, page):
    first = visit("extra-page")
    assert not any(label.startswith("Are you legally") for label in first)
    Controls(page, timeout_ms=2000).click(page.get_by_role("button", name="Next"))
    second = read_fields(page, "Airbnb")
    assert len(second) == 2 and page.get_by_role("button", name="Submit application").is_visible()


def test_wording_changes_keep_the_element_but_change_the_question(visit):
    reworded = visit("sponsorship", "reword", "add-field")
    assert any("need visa sponsorship" in label for label in reworded)
    assert "What first put this opening in front of you?" in reworded
    assert "Are you at least 18 years of age?" in reworded
    assert not any(label.startswith("Are you legally authorized") for label in reworded)
    assert HEARD in [loc.value for f in reworded.values() for loc in f.locators]


def test_every_change_alters_the_page():
    for name in CHANGES:
        assert build([name]) != build(), name
