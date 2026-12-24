"""A system is known by its page, on any address; one kind of mark is never enough."""

import json
from pathlib import Path
from types import SimpleNamespace

from hireloop import cache, portal

FIXTURES = Path(__file__).parent / "fixtures" / "portals"


def page(assets, names, action="", form=""):
    fields = [{"tag": "input", "name": n} for n in names]
    return {"assets": assets, "tree": {"tag": "body", "kids": [
        {"tag": "form", "action": action, "id": form, "kids": fields}]}}


ACME = page(["cdn.hire.test", "fonts.test"], ["cards[1a][field0]", "cards[1a][field1]", "eeo[gender]", "email"],
            "jobs.acme.test/postings/123/apply", "application-form-9")
GLOBEX = page(["cdn.hire.test", "fonts.test"], ["cards[9b][field0]", "cards[9b][field1]", "eeo[gender]", "email"],
              "careers.globex.test/postings/77/apply", "application-form-2")
OTHER = page(["assets.other.test", "fonts.test"], ["q_1", "q_2", "q_3", "email"], "x.test/send", "f")


def known(**pages):
    return {name: portal.marks(shape) for name, shape in pages.items()}


def test_the_same_system_at_another_address_is_recognised():
    assert portal.recognise(portal.marks(GLOBEX), known(hire=ACME, other=OTHER)) == "hire"


def test_another_system_is_new():
    assert portal.recognise(portal.marks(OTHER), known(hire=ACME)) is None


def test_one_kind_of_mark_is_not_enough():
    only_assets = page(["cdn.hire.test"], ["something"], "z.test/elsewhere")
    assert portal.recognise(portal.marks(only_assets), known(hire=ACME)) is None


def test_a_mark_seen_on_two_systems_counts_for_neither():
    twin = page(["cdn.hire.test", "fonts.test"], ["cards[1][field0]"], "a.test/postings/1/apply", "application-form-1")
    assert portal.recognise(portal.marks(GLOBEX), known(hire=ACME, twin=twin)) is None


def test_the_cache_keeps_marks_and_every_address_it_has_seen(tmp_path):
    log = SimpleNamespace(write=lambda *a, **k: None)
    for host, shape in (("jobs.acme.test", ACME), ("careers.globex.test", GLOBEX)):
        snap = cache.load(tmp_path, log, "m")
        snap.learn_site("hire", {"recognise": {"hosts": [host], "markers": [],
                                               "marks": {k: sorted(v) for k, v in portal.marks(shape).items()}}})
        snap.save("r", log)
    snap = cache.load(tmp_path, log, "m")
    assert snap.site(["jobs.acme.test"], lambda at: False)[0] == "hire"
    assert snap.site(["careers.globex.test"], lambda at: False)[0] == "hire"
    assert portal.recognise(portal.marks(ACME), snap.marks()) == "hire"


def saved(name):
    """A cleaned page structure of a public application form, taken before anything was filled."""
    return portal.marks(json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8")))


def test_a_second_company_on_the_same_system_is_recognised_from_real_saved_pages():
    first, second = saved("teamtailor-a"), saved("teamtailor-b")
    assert portal.recognise(second, {"first": first, "other": portal.marks(OTHER)}) == "first"
    assert portal.recognise(first, {"second": second, "other": portal.marks(OTHER)}) == "second"
    assert portal.recognise(portal.marks(OTHER), {"first": first}) is None
