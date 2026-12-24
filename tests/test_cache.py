"""The learned cache: closed schema, four levels, versions, rollback."""

import json
import os
from types import SimpleNamespace

import pytest

from hireloop import cache
from hireloop.meanings import KINDS
from hireloop.types import Field, Job, Locator, Meaning, Option

AUTH = Meaning("work_authorized", "US", "now", "positive", None)
SPONSOR = Meaning("needs_sponsorship", "US", "now_or_future", "positive", "this")
YES_NO = (Option("Yes"), Option("No"))
MAP = {"yes": "yes", "no": "no"}


class Log:
    def __init__(self):
        self.events = []

    def write(self, event, **fields):
        self.events.append((event, fields))


def load(path, log=None, version="v1"):
    return cache.load(path, log or Log(), version)


def field(key="are you authorized", **kw):
    return Field(key=key, label=key, control="combobox", options=YES_NO, **kw)


def learned(tmp_path, meaning=AUTH, f=None):
    snap = load(tmp_path)
    snap.learn_question(f or field(), meaning, MAP, "person")
    return snap.save("run-1", Log())


def test_a_missing_cache_is_empty_and_saves_nothing_when_nothing_was_learned(tmp_path):
    snap = load(tmp_path / "c")
    assert snap.version == 0 and snap.question(field()) is None
    assert snap.save("run", Log()) is None
    assert not (tmp_path / "c" / "CURRENT").exists()


def test_what_one_run_learns_the_next_finds(tmp_path):
    assert learned(tmp_path) == 1
    entry = load(tmp_path).question(field())
    assert (entry.meaning, entry.options, entry.learned_by) == (AUTH, MAP, "person")
    assert learned(tmp_path) is None  # the same again is not a new version


def test_a_question_matches_only_with_the_same_context_and_options(tmp_path):
    snap = load(tmp_path)
    snap.learn_question(field(), AUTH, MAP, "person", options_settle=True)
    snap.save("r", Log())
    snap = load(tmp_path)
    assert snap.question(field()).meaning == AUTH
    assert snap.question(field(context="countries")) is None
    assert snap.question(Field(key="are you authorized", label="x", control="text")) is None


JOB = Job("u", "greenhouse", "acme", "1", "US", "Acme")
OTHER = Job("u", "greenhouse", "other", "2", "US", "Other")


def test_site_company_and_job_levels_and_company_wins(tmp_path):
    snap = load(tmp_path)
    by_id, own = Locator("id", "a"), Locator("label", "A")
    snap.learn_site("greenhouse", {"recognise": {"hosts": ["job-boards.greenhouse.io"],
                                                 "markers": [{"by": "css", "value": "form#f"}]},
                                   "standard": {"first_name": vars(Meaning("first_name"))}})
    snap.learn_method(JOB, "fill:combobox", "type_then_pick", "ok", level="site_type")
    snap.learn_method(JOB, "fill:combobox", "open_then_pick", "x")
    snap.learn_locators(JOB, Field(key="k", label="k", control="text"), (by_id,))
    snap.learn_job(JOB, ["k"])
    snap.save("r", Log())
    snap = load(tmp_path)
    named = Field(key="k", label="k", control="text", locators=(Locator("name", "first_name"), own))
    assert snap.standard("greenhouse", named) == Meaning("first_name")
    assert snap.standard("lever", named) is None
    assert snap.method(JOB, "fill:combobox") == ("open_then_pick", "company")
    assert snap.method(OTHER, "fill:combobox") == ("type_then_pick", "site_type")
    assert snap.method(JOB, "nothing") is None
    assert snap.locators(JOB, named) == (by_id,) + named.locators
    assert snap.locators(OTHER, named) == named.locators
    assert snap.form_changed(JOB, ["k"]) is False and snap.form_changed(JOB, ["k", "l"]) is True
    assert snap.form_changed(OTHER, ["k"]) is None
    assert snap.company("greenhouse", "acme") and snap.company("greenhouse", "other") is None
    assert snap.site(["job-boards.greenhouse.io"], lambda at: False)[0] == "greenhouse"
    assert snap.site(["careers.acme.example"], lambda at: at.value == "form#f")[0] == "greenhouse"
    assert snap.site(["careers.acme.example"], lambda at: False) is None


def test_a_saved_unknown_is_kept_until_the_rules_change(tmp_path):
    snap = load(tmp_path)
    snap.learn_question(field(), Meaning("unknown"), {}, "ai")
    snap.save("r", Log())
    assert load(tmp_path).question(field()).meaning == Meaning("unknown")
    assert load(tmp_path, version="v2").question(field()) is None


@pytest.mark.parametrize("learn", [
    lambda s: s.learn_site("g", {"answer": "Jordan"}),
    lambda s: s.learn_site("g", {"submit": [{"by": "id", "value": "a", "typed": "Jordan"}]}),
    lambda s: s.learn_site("g", {"form_url": "https://x.example/?email=a@example.com"}),
    lambda s: s.learn_company("g", "a", {"hosts": ["x.example?q=1"]}),
    lambda s: s.learn_company("g", "a", {"value": "Jordan"}),
    lambda s: s.learn_question(field(), AUTH, {"yes": "yes"}, "person"),
    lambda s: s.learn_question(field(), AUTH, {"yes": "Jordan", "no": "no"}, "person"),
    lambda s: s.learn_question(field(), AUTH, MAP, "guess"),
    lambda s: s.learn_question(field(), AUTH, MAP, "rule"),
], ids=["extra site key", "extra locator key", "query in url", "query in host", "extra company key",
        "not all options", "free text canonical", "who learned", "rules are not saved"])
def test_there_is_no_place_for_a_value(tmp_path, learn):
    snap = load(tmp_path)
    with pytest.raises(cache.CacheError):
        learn(snap)
    assert snap.save("r", Log()) is None


@pytest.mark.parametrize("damage", [
    "", "{", "[]", "{}",
    lambda d: d | {"schema": 2}, lambda d: d | {"schema": None}, lambda d: d | {"extra": 1},
    lambda d: d | {"questions": {"k": [d["questions"]["are you authorized"][0] | {"value": "x"}]}},
], ids=["empty", "broken", "list", "no fields", "newer schema", "null schema", "extra top", "extra entry"])
def test_a_bad_file_is_refused_left_in_place_and_relearned(tmp_path, damage):
    learned(tmp_path)
    path = tmp_path / "versions" / "1.json"
    text = damage if isinstance(damage, str) else json.dumps(damage(json.loads(path.read_text("utf-8"))))
    path.write_text(text, encoding="utf-8")
    log = Log()
    snap = load(tmp_path, log)
    assert snap.question(field()) is None and log.events[0][0] == "cache_refused"
    assert learned(tmp_path) == 2
    assert path.read_text("utf-8") == text


def test_two_runs_at_once_both_keep_their_learning(tmp_path):
    a, b = load(tmp_path), load(tmp_path)
    a.learn_question(field("first"), AUTH, MAP, "person")
    b.learn_question(field("second"), SPONSOR, MAP, "person")
    a.save("a", Log()), b.save("b", Log())
    snap = load(tmp_path)
    assert snap.question(field("first")) and snap.question(field("second"))


def test_two_runs_that_disagree_keep_neither(tmp_path):
    a, b = load(tmp_path), load(tmp_path)
    a.learn_question(field(), AUTH, MAP, "person")
    b.learn_question(field(), SPONSOR, MAP, "person")
    a.save("a", Log())
    log = Log()
    b.save("b", log)
    assert load(tmp_path).question(field()) is None
    assert log.events[-1][1]["clashes"] == ["are you authorized"]


def test_a_run_may_correct_what_it_loaded(tmp_path):
    learned(tmp_path)
    assert learned(tmp_path, SPONSOR) == 2
    assert load(tmp_path).question(field()).meaning == SPONSOR


def test_a_held_lock_means_no_save(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "LOCK_WAIT_S", 0.1)
    os.makedirs(tmp_path, exist_ok=True)
    (tmp_path / ".lock").write_text("held")
    log = Log()
    snap = load(tmp_path)
    snap.learn_question(field(), AUTH, MAP, "person")
    assert snap.save("r", log) is None
    assert log.events[0][0] == "error" and not (tmp_path / "CURRENT").exists()


def test_rollback_points_back_and_deletes_nothing(tmp_path):
    learned(tmp_path)
    learned(tmp_path, SPONSOR)
    cache.rollback(tmp_path, 1)
    assert load(tmp_path).question(field()).meaning == AUTH
    assert (tmp_path / "versions" / "2.json").exists()
    assert learned(tmp_path, SPONSOR, field("new")) == 3
    for bad in (9, 0, -1):
        with pytest.raises(cache.CacheError):
            cache.rollback(tmp_path, bad)


def test_the_cache_command_shows_and_rolls_back(tmp_path, capsys):
    from hireloop.cli import main
    learned(tmp_path)
    learned(tmp_path, SPONSOR)
    assert main(["cache", "rollback", "1", "--cache", str(tmp_path)]) == 0
    assert "version 1: " in capsys.readouterr().out
    assert main(["cache", "rollback", "7", "--cache", str(tmp_path)]) == 1
    (tmp_path / "CURRENT").write_text("x")
    assert main(["cache", "show", "--cache", str(tmp_path)]) == 1


def test_a_work_status_meaning_known_only_from_the_ai_is_not_saved_as_usable(tmp_path):
    snap = load(tmp_path)
    snap.learn_question(field(), AUTH, MAP, "ai")
    snap.save("r", Log())
    entry = load(tmp_path).question(field())
    assert entry.meaning == Meaning("unknown") and entry.options == {}
    assert load(tmp_path, version="v2").question(field()) is None


def test_the_same_meaning_from_a_person_is_saved(tmp_path):
    assert learned(tmp_path) == 1
    assert load(tmp_path).question(field()).meaning == AUTH


def test_an_ai_work_status_entry_already_on_disk_is_not_used(tmp_path):
    learned(tmp_path)
    path = tmp_path / "versions" / "1.json"
    path.write_text(path.read_text("utf-8").replace('"person"', '"ai"'), encoding="utf-8")
    assert load(tmp_path).question(field()) is None


def test_every_untrusted_name_is_a_real_meaning():
    assert cache.AI_UNTRUSTED <= set(KINDS) and "work_authorized" in cache.AI_UNTRUSTED


@pytest.mark.parametrize("learn", [
    lambda s: s.learn_site("g", {"pages": [{"id": 5}]}),
    lambda s: s.learn_company("g", "a", {"hosts": ["x.example#jordan"]}),
    lambda s: s.learn_company("g", "a", {"hosts": ["jordan@x.example"]}),
    lambda s: s.learn_method(JOB, "fill:text", "set_value", "ok", level="job"),
], ids=["wrong type", "fragment in host", "user in host", "unknown level"])
def test_refused_shapes(tmp_path, learn):
    with pytest.raises(cache.CacheError):
        learn(load(tmp_path))


@pytest.mark.parametrize("spoil", [
    lambda e: {k: v for k, v in e.items() if k != "meanings_id"},
    lambda e: e | {"meaning": {"meaning": "work_authorized"}},
    lambda e: e | {"options": {"yes": "Jordan Sample", "no": "no"}},
], ids=["missing field", "half a meaning", "free text in options"])
def test_a_spoilt_entry_on_disk_refuses_the_file(tmp_path, spoil):
    learned(tmp_path)
    path = tmp_path / "versions" / "1.json"
    data = json.loads(path.read_text("utf-8"))
    data["questions"]["are you authorized"] = [spoil(data["questions"]["are you authorized"][0])]
    path.write_text(json.dumps(data), encoding="utf-8")
    log = Log()
    assert load(tmp_path, log).version == 0 and log.events[0][0] == "cache_refused"


def test_a_current_file_that_is_not_plain_digits_is_refused(tmp_path):
    learned(tmp_path)
    (tmp_path / "CURRENT").write_text("+1")
    assert load(tmp_path).version == 0


_DAMAGED = {
    "locator": {"companies": {"greenhouse/acme": {"locators": {"email": [{}]}}}},
    "policy": {"companies": {"greenhouse/acme": {"policy": {"fill": {}}}}},
    "job": {"jobs": {"greenhouse/acme/1": {}}},
    "standard": {"site_types": {"greenhouse": {"standard": {"email": {}}}}},
    "marker": {"site_types": {"greenhouse": {"recognise": {"markers": [{"by": "id"}]}}}},
    "null meaning": {"site_types": {"greenhouse": {"standard": {"email": {"meaning": None}}}}},
    "boolean schema": {"schema": True},
}


@pytest.mark.parametrize("text", [
    *(json.dumps({"schema": 1, "version": 1, "parent": 0, "created": "t", "created_by_run": "r", "site_types": {},
                  "companies": {}, "jobs": {}, "questions": {}} | damage) for damage in _DAMAGED.values()),
    "[" * 200_000,
], ids=[*_DAMAGED, "deep nesting"])
def test_a_damaged_file_that_is_valid_json_is_refused_and_kept(tmp_path, text):
    (tmp_path / "versions").mkdir()
    (tmp_path / "versions" / "1.json").write_text(text, encoding="utf-8")
    (tmp_path / "CURRENT").write_text("1", encoding="utf-8")
    events = []
    log = SimpleNamespace(write=lambda event, **fields: events.append(event))
    snapshot = cache.load(tmp_path, log, "m1")
    assert events == ["cache_refused"] and snapshot.version == 0
    assert snapshot.company("greenhouse", "acme") is None
    with pytest.raises(cache.CacheError):
        cache.rollback(tmp_path, 1)
    snapshot.learn_company("greenhouse", "acme", {"name": "Acme"})
    assert snapshot.save("r2", log) == 2
    assert (tmp_path / "versions" / "1.json").read_text(encoding="utf-8") == text


def test_a_partial_entry_is_refused_on_learning_too(tmp_path):
    snapshot = cache.load(tmp_path, SimpleNamespace(write=lambda *a, **k: None), "m1")
    with pytest.raises(cache.CacheError):
        snapshot.learn_company("greenhouse", "acme", {"policy": {"fill": {"method": "type"}}})


def test_an_unknown_read_again_after_the_reading_changed_is_found_on_the_next_visit(tmp_path):
    """Kept with its old version, it was bought again on every later visit."""
    unknown = Meaning("unknown")
    for version in ("m1", "m2"):
        snap = load(tmp_path, version=version)
        assert snap.question(field()) is None
        snap.learn_question(field(), unknown, {}, "ai")
        snap.save(f"run-{version}", Log())
    assert load(tmp_path, version="m2").question(field()) is not None
