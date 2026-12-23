"""One broken step is repaired on the LOCAL COPY of the form, changed between read and fill. The AI is scripted."""

import json
from pathlib import Path

import pytest

from experiments.local_form import AUTHORIZED, HEARD, NONCOMPETE, render
from hireloop import agent, cache, meanings, repair
from hireloop.browser import open_page
from hireloop.runlog import RunLog
from hireloop.types import Meaning

ROOT = Path(__file__).resolve().parents[1]
URL = "https://boards.greenhouse.io/embed/job_app?for=acme&token=1"
NONCOMPETE_MEANS = Meaning("noncompete", polarity="positive", employer="other")
AUTHORIZED_MEANS = Meaning("work_authorized", "JOB", "now", "positive")
HEARD_MEANS = Meaning("how_heard")


class Form:
    """A run on the local form, whose page can be swapped for a changed one."""

    def __init__(self, page, tmp_path, monkeypatch):
        self.page, self.body, self.asked, self.reply = page, render(), [], {"meaning": "unknown"}
        page.route("**/*", lambda route: route.fulfill(body=self.body, content_type="text/html; charset=utf-8"))

        def ask(**kwargs):
            questions = json.loads(kwargs["prompt"])["questions"]
            self.asked.append([q["label"] for q in questions])
            return {"answers": [{"n": q["n"], "meaning": self.reply, "options": {}} for q in questions]}

        monkeypatch.setattr(agent.ai, "ask", ask)
        self.cache = tmp_path / "cache"
        self.log = RunLog(tmp_path / "runs", site="greenhouse", company="acme")
        profile_path = ROOT / "profiles" / "test.json"
        self.snap = cache.load(self.cache, self.log, meanings.VERSION)
        self.run = agent.Run(page, URL, self.snap, agent.profiles.load(profile_path), profile_path, self.log, False)
        self.job, _ = self.run.open()
        self.fields = [self.run.list_options(self.job, f) for f in self.run.read(self.job)]

    def field(self, ident):
        return next(f for f in self.fields if f.locators[0].value == ident)

    def change(self, name):
        self.body = render([name])
        self.page.reload()

    def repair(self, ident, meaning):
        return repair.repair(self.run, self.job, self.field(ident), meaning, {f.key for f in self.fields})

    def saved(self):
        self.snap.save(self.log.run_id, self.log)
        current = self.cache / "CURRENT"
        if not current.exists():
            return None
        return json.loads((self.cache / "versions" / f"{current.read_text()}.json").read_text(encoding="utf-8"))

    def value(self, ident):
        shown = self.page.locator(f"[id='{ident}']").locator("xpath=..").locator(".chosen")
        return shown.inner_text() if shown.count() else None


@pytest.fixture
def form(tmp_path, monkeypatch):
    with open_page() as page:
        yield Form(page, tmp_path, monkeypatch)


def test_a_new_id_is_found_by_its_wording_without_the_ai(form):
    form.change("rename-id")
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is True
    assert form.value("q_work_permit") == "Yes" and form.asked == []
    saved = form.saved()["companies"]["greenhouse/acme"]
    field = form.field(AUTHORIZED)
    assert saved["locators"][field.key][0]["value"] == "q_work_permit"
    assert saved["policy"][f"fill:{field.key}"]["reason"] == "repaired"


def test_a_moved_field_is_found_again_without_the_ai(form):
    form.change("move")
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is True
    assert form.value(AUTHORIZED) == "Yes" and form.asked == []


def test_a_new_control_type_is_filled_as_the_new_control(form):
    form.change("control")
    assert form.repair(NONCOMPETE, NONCOMPETE_MEANS) is True
    assert form.page.locator(f"input[name='{NONCOMPETE}']:checked").count() == 1 and form.asked == []


def test_a_reworded_field_takes_one_ai_call(form):
    form.change("reword")
    form.reply = {"meaning": "how_heard"}
    assert form.repair(HEARD, HEARD_MEANS) is True
    assert form.asked == [["What first put this opening in front of you?*"]]
    assert form.value(HEARD) == "LinkedIn"
    assert [entry[0]["learned_by"] for entry in form.saved()["questions"].values()] == ["ai"]


def test_an_authorization_reworded_to_sponsorship_is_never_healed(form):
    form.change("sponsorship")
    form.reply = {"meaning": "work_authorized", "country": "JOB", "when": "now", "polarity": "positive"}
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is False
    assert form.value(AUTHORIZED) == "" and form.saved() is None
    assert form.asked == []  # a work-status reading by the AI would not be used, so none is bought


def test_a_renamed_work_status_question_goes_to_a_person(form):
    form.change("rename")
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is False
    assert form.value("q_work_permit") == "" and form.asked == [] and form.saved() is None


def test_an_ai_reading_that_differs_heals_nothing(form):
    form.change("reword")
    form.reply = {"meaning": "why_company"}
    assert form.repair(HEARD, HEARD_MEANS) is False
    assert len(form.asked) == 1 and form.value(HEARD) == "" and form.saved() is None


def test_a_repair_whose_readback_fails_saves_nothing(form, monkeypatch):
    form.change("rename-id")
    monkeypatch.setattr(form.run, "fill", lambda *a: (False, "open_then_pick", "Yes", ""))
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is False and form.saved() is None


def test_a_repair_that_raises_is_a_failed_repair(form, monkeypatch):
    form.change("rename-id")

    def broken(*args):
        raise RuntimeError("page gone")

    monkeypatch.setattr(form.run, "fill", broken)
    assert form.repair(AUTHORIZED, AUTHORIZED_MEANS) is False and form.saved() is None


def test_without_the_ai_a_reworded_field_is_not_repaired(form):
    form.change("reword")
    form.run.no_ai = True
    assert form.repair(HEARD, HEARD_MEANS) is False and form.asked == []
