"""What goes into shared/: how a system looks and what a question means, never who applied where."""

import json

import pytest

from hireloop import cache, shared
from hireloop.types import Meaning

PROFILE = {"facts": {"first_name": "Will", "last_name": "Zyxenko", "email": "will@marker.test", "city": "Quillby",
                     "school": "Vantor Institute", "current_company": "Brimworks Ltd", "current_title": "Engineer",
                     "country_of_residence": "United States", "prior_employers": ["Dellforge"],
                     "years_experience": "7", "a_field_added_later": "Mossgate"},
           "skills": [{"name": "Python"}],
           "answer_book": {"why us|host|Orlacorp": "I like marsh birds"}, "agreed": {}}
GPA = Meaning("first_name")


def words():
    return shared.Private(PROFILE, {"q|Fennick": "Grey herons"}, ["Harbourne"])


def publish(tmp_path, label, *, meaning=GPA, options=None, fixed=True, context=None, fingerprint=None,
            company="Acme", address="acme", site="greenhouse"):
    shared.publish(tmp_path, words(), systems={}, company=company, address=address, site=site,
                   questions=[(label, context, meaning, options or {}, "ai", fixed, fingerprint)])
    return shared.load(tmp_path)["questions"]


def test_a_plain_wording_is_shared_with_no_trace_of_the_job(tmp_path):
    found = publish(tmp_path, "Why do you want to work at Acme? First name")
    assert list(found) == ["why do you want to work at {company} first name"]
    assert "acme" not in (tmp_path / shared.FILE).read_text(encoding="utf-8").lower()
    assert set(json.loads((tmp_path / shared.FILE).read_text(encoding="utf-8"))) == \
        {"schema", "version", "systems", "questions"}


def test_every_detail_that_is_not_on_the_free_list_blocks(tmp_path):
    for label in ("Do you live in Quillby?", "Did you study at Vantor Institute?", "Is Brimworks your employer?",
                  "Still at Dellforge?", "Zyxenko, is that you?", "Have you heard of Orlacorp?",
                  "Do you know Fennick?", "Grey herons?", "Harbourne first name", "Is Mossgate near you?",
                  "Tell us, Will, your first name"):
        assert publish(tmp_path, label) == {}, label


def test_free_values_and_ordinary_words_do_not_block(tmp_path):
    for label in ("Will you need a visa in the United States?", "Are you a Python Engineer with 7 years?"):
        assert publish(tmp_path, label), label


def test_a_custom_or_unknown_meaning_and_an_ai_work_status_are_never_shared(tmp_path):
    for meaning in (Meaning("custom"), Meaning("unknown"), Meaning("work_authorized")):
        assert publish(tmp_path, "Ordinary words", meaning=meaning) == {}


def test_without_a_company_name_no_wording_is_shared(tmp_path):
    assert publish(tmp_path, "First name", company="") == {}
    assert publish(tmp_path, "First name at acme corp", company="Acme Incorporated", address="acme corp") == {}


def test_options_found_by_typing_are_not_shared(tmp_path):
    found = publish(tmp_path, "Where are you", options={"quillby united states": "x"}, fixed=False)
    assert [e["options"] for e in found["where are you"]] == [{}]
    assert publish(tmp_path / "b", "Where are you", options={"a": "a"}, fixed=False, fingerprint="sha256:1") == {}
    assert publish(tmp_path / "c", "Where are you", options={"quillby": "quillby"}) == {}


def test_a_system_is_built_from_an_allow_list(tmp_path):
    marks = {"assets": {"cdn.greenhouse.io", "static.acme.com"}, "form": {"path acme", "form application-form"},
             "names": {"question_#", "dellforge_ref"}}
    systems = {"greenhouse": {"marks": marks, "standard": {}},
               "jobs.acme.com": {"marks": {"names": {"x"}}, "standard": {}}}
    shared.publish(tmp_path, words(), systems=systems, questions=[], company="Acme")
    assert shared.load(tmp_path)["systems"] == {"greenhouse": {"standard": {}, "marks": {
        "assets": ["cdn.greenhouse.io"], "form": ["form application-form"], "names": ["question_#"]}}}


def test_a_file_with_a_place_for_who_applied_is_not_read(tmp_path):
    (tmp_path / shared.FILE).write_text(json.dumps(shared.empty() | {"jobs": {}}), encoding="utf-8")
    assert shared.load(tmp_path) == shared.empty()


def test_the_person_is_asked_first_and_the_shared_file_second(tmp_path):
    from hireloop.types import Field

    class Log:
        def write(self, *args, **kwargs):
            pass

    publish(tmp_path, "First name")
    field = Field(key="first name", label="First name", control="text", section="", help="",
                  page={"index": 0, "id": None}, required=True, unsure=False, options=(), options_complete=True,
                  context=None, locators=())
    snap = cache.load(tmp_path / "cache", Log(), "v", shared.load(tmp_path))
    assert snap.question(field).meaning == GPA
    snap._data["questions"]["first name"] = [{"context": None, "options_fingerprint": None, "meanings_id": None,
                                              "meaning": {"meaning": "last_name"}, "options": {}, "learned_by": "ai"}]
    assert snap.question(field).meaning.meaning == "last_name"


def test_the_shared_file_has_one_writer_with_two_callers():
    from pathlib import Path

    code = Path(shared.__file__).parent
    found = [(path.name, line.strip()) for path in code.rglob("*.py")
             for line in path.read_text(encoding="utf-8").splitlines()
             if "publish(" in line and not line.strip().startswith("def publish")]
    assert sorted(name for name, _ in found) == ["agent.py", "shared.py"], found


def test_a_site_known_by_its_own_address_shares_no_wording(tmp_path):
    assert publish(tmp_path, "First name", site="jobs.acme.com") == {}


def test_this_jobs_company_is_withheld_however_it_is_written(tmp_path):
    for n, (label, options) in enumerate([("How did you hear about us?", {"acme careers page": "x"}),
                                          ("Why Acme?", None), ("First name acme_ref", None)]):
        assert publish(tmp_path / str(n), label, options=options, company="Acme Inc", address="a1") == {}, label
    systems = {"greenhouse": {"marks": {"form": {"form acmeapply"}}, "standard": {"acmeinc_mail": {"meaning": "email"}}},
               "workday": {"marks": {"assets": {"acme.wd5.myworkdayjobs.com", "other.myworkdayjobs.com"}}}}
    shared.publish(tmp_path, words(), systems=systems, questions=[], company="Acme Inc", address="acme")
    assert shared.load(tmp_path)["systems"] == {name: {"marks": {}, "standard": {}} for name in systems}


def test_the_move_of_one_persons_data_shares_systems_and_no_wording(tmp_path):
    (tmp_path / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
    learned = {"schema": 1, "version": 1, "parent": 0, "created": "x", "created_by_run": "x", "companies": {},
               "jobs": {}, "site_types": {"greenhouse": {"recognise": {"hosts": [], "marks": {"names": ["question_#"]}}}},
               "questions": {"first name": [{"context": None, "options_fingerprint": None, "meaning":
                             {"meaning": "first_name", "country": None, "when": None, "polarity": None,
                              "employer": None}, "options": {}, "learned_by": "ai", "meanings_id": None}]}}
    (tmp_path / "cache" / "versions").mkdir(parents=True)
    (tmp_path / "cache" / "versions" / "1.json").write_text(json.dumps(learned), encoding="utf-8")
    (tmp_path / "cache" / "CURRENT").write_text("1", encoding="utf-8")
    shared.from_cache(tmp_path / "shared", tmp_path / "profile.json", tmp_path / "runs", tmp_path / "cache")
    found = shared.load(tmp_path / "shared")
    assert list(found["systems"]) == ["greenhouse"] and found["questions"] == {}


def test_an_unknown_kind_of_mark_and_an_unlisted_host_are_dropped(tmp_path):
    marks = {"brandnew": {"jobs/brimco/4711"}, "assets": {"brimco.greenhouse.io", "boards.greenhouse.io"}}
    shared.publish(tmp_path, words(), systems={"greenhouse": {"marks": marks}}, questions=[], company="Acme")
    assert shared.load(tmp_path)["systems"]["greenhouse"]["marks"] == {"assets": ["boards.greenhouse.io"]}


def test_a_company_of_two_letters_blocks_as_it_is_written(tmp_path):
    person = {"facts": {"current_company": "HP Inc", "prior_employers": ["EY"]}}
    private = shared.Private(person, {}, [])
    assert private.in_text("Have you worked at EY before?") and private.in_text("HP experience")
    assert not private.in_text("They say hello")


def test_countries_services_and_the_state_inside_a_line_do_not_block():
    person = {"facts": {"current_location": "Quillby, Texas, United States", "state": "Texas",
                        "how_heard": ["LinkedIn"], "email": "a@marker.test"}}
    private = shared.Private(person, {}, [])
    for text in ("Are you in the United States?", "Your LinkedIn profile", "Do you live in Texas?"):
        assert not private.in_text(text), text
    assert private.in_text("Do you live in Quillby?") and private.in_text("Write to a@marker.test")


@pytest.mark.parametrize("meaning", ["legal_name", "noncompete", "privacy_ack"])
def test_a_legal_or_consent_meaning_is_never_shared_whoever_asks(tmp_path, meaning):
    assert publish(tmp_path, "Ordinary words", meaning=Meaning(meaning)) == {}


def test_a_persons_own_reading_is_neither_written_nor_read(tmp_path):
    shared.publish(tmp_path, words(), systems={}, company="Acme", site="greenhouse",
                   questions=[("First name", None, GPA, {}, "person", True, None)])
    assert shared.load(tmp_path)["questions"] == {}
    publish(tmp_path, "First name")
    data = shared.load(tmp_path)
    data["questions"]["first name"][0]["learned_by"] = "person"
    (tmp_path / shared.FILE).write_text(json.dumps(data), encoding="utf-8")
    assert shared.load(tmp_path) == shared.empty()


def test_a_file_that_cannot_be_read_is_put_aside_not_written_over(tmp_path):
    (tmp_path / shared.FILE).write_text("{half", encoding="utf-8")
    assert publish(tmp_path, "First name")
    assert (tmp_path / (shared.FILE + ".bad")).read_text(encoding="utf-8") == "{half"


def test_data_that_would_not_read_back_is_not_written(tmp_path):
    publish(tmp_path, "First name")
    before = (tmp_path / shared.FILE).read_bytes()
    with pytest.raises(cache.CacheError):
        publish(tmp_path, "Where are you", options={"a": 1})
    assert (tmp_path / shared.FILE).read_bytes() == before


def test_an_answer_that_was_only_lent_to_the_run_blocks_too(tmp_path):
    (tmp_path / "profile.json").write_text(json.dumps({"facts": {}}), encoding="utf-8")
    words = shared.person_words(tmp_path / "profile.json", tmp_path / "runs",
                                lent=({"q|*run": "Grey herons"}, {"i agree|*run": "2026-12-24"}))
    assert words.in_text("Do you like grey herons?") and not words.in_text("Do you like herons?")


def test_a_reading_whose_detail_names_the_company_or_the_person_is_not_shared(tmp_path):
    """arch P1: ``detail`` holds words the AI copied from the question; they pass the same door as the rest."""
    for detail in ("Acme", "Zyxenko", "Orlacorp"):
        assert publish(tmp_path, "First name", meaning=Meaning("first_name", detail=detail)) == {}, detail
    assert publish(tmp_path, "First name", meaning=Meaning("first_name", detail="given"))


def test_a_company_that_stands_only_in_what_was_worked_out_is_kept_out(tmp_path):
    """arch W1 point 3: the runs may be deleted while worked.json still names who was applied to."""
    (tmp_path / "profile.json").write_text(json.dumps(PROFILE), encoding="utf-8")
    kept = {json.dumps(["why us", [], "jobs.lever.co|hollowgate"]): {},
            json.dumps(["why here", [], "page:https://boards.greenhouse.io/quarrystone/jobs/7"]): {},
            json.dumps(["anything", [], "*"]): {}}
    (tmp_path / "worked.json").write_text(json.dumps(kept), encoding="utf-8")
    private = shared.person_words(tmp_path / "profile.json", tmp_path / "runs")
    for said in ("Have you heard of Hollowgate?", "Do you know Quarrystone?"):
        assert private.in_text(said), said
    assert not private.in_text("Have you heard of anything?")
