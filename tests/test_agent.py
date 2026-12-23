"""First run and repeat on a local Greenhouse-style form, with the AI stubbed."""

import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page

ROOT = Path(__file__).resolve().parents[1]
FORM = (ROOT / "tests" / "fixtures" / "greenhouse.html").read_text(encoding="utf-8")


def url(company):
    return f"https://boards.greenhouse.io/embed/job_app?for={company}&token=1"


@pytest.fixture
def page():
    with open_page() as opened:
        opened.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        yield opened


@pytest.fixture
def calls(monkeypatch):
    asked = []

    def ask(**kwargs):
        asked.append(kwargs["prompt"])
        unknown = {"meaning": "unknown"}
        count = kwargs["prompt"].count('"n":')
        return {"answers": [{"n": n, "meaning": unknown, "options": {}} for n in range(count)]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    return asked


def apply(page, company, tmp_path, **kwargs):
    return agent.run(page, url(company), cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                     profile_path=ROOT / "profiles" / "test.json", **kwargs)


def test_a_repeat_at_another_company_asks_the_ai_nothing(page, calls, tmp_path):
    first = apply(page, "acme", tmp_path)
    assert (first["outcome"], first["reason"]) == ("ready", None)
    assert len(calls) == 1 and "Zorp" in calls[0] and "Jordan" not in calls[0]
    second = apply(page, "globex", tmp_path, no_ai=True)
    assert (second["outcome"], second["reason"]) == ("ready", None)
    assert len(calls) == 1
    assert second["success"]["ok"] and second["success"]["submit_not_pressed"]


def test_a_first_run_that_may_not_use_the_ai_fails_and_says_why(page, calls, tmp_path):
    end = apply(page, "acme", tmp_path, no_ai=True)
    assert end["outcome"] == "failed" and end["reason"].startswith("ai needed") and not calls


def test_a_required_question_with_no_answer_stops_for_a_person(page, calls, tmp_path):
    page.unroute("**/*")
    body = FORM.replace('<input id="question_2">', '<input id="question_2" required>')
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "needs_person" and "Zorp" in end["reason"]
    assert not end["success"]["ok"]


VISA = """<label for="question_3">Sponsorship zorp?</label>
  <select id="question_3" REQUIRED><option value="">Choose</option><option value="1">Yes</option><option value="0">No</option></select>
  <button>Submit application</button>"""


def serve(page, body):
    page.unroute("**/*")
    page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))


def test_a_work_status_meaning_from_the_ai_alone_stops_unanswered_and_unsaved(page, monkeypatch, tmp_path):
    reading = {"meaning": "needs_sponsorship", "country": "JOB", "when": "now_or_future", "polarity": "positive"}

    def ask(**kwargs):
        asked = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {"Yes": "yes", "No": "no"},
                             "meaning": reading if "zorp?" in q["label"] else {"meaning": "unknown"}} for q in asked]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.meanings, "guard", lambda field, proposed: proposed)
    serve(page, FORM.replace("<button>Submit application</button>", VISA.replace("REQUIRED", "required")))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "needs_person" and "Sponsorship zorp?" in end["reason"]
    assert page.locator("#question_3").input_value() == ""
    saved = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "cache" / "versions").glob("*.json"))
    assert "sponsorship zorp" not in json.dumps(json.loads(saved or "{}").get("questions", {}))


def test_the_same_kind_of_question_matched_by_a_rule_is_filled(page, calls, tmp_path):
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "ready"
    assert page.locator("#question_1").input_value() == "1"
    assert not any("legally authorized" in prompt for prompt in calls)


def test_an_optional_work_status_question_from_the_ai_is_left_blank_and_not_asked_again(page, monkeypatch, tmp_path):
    reading = {"meaning": "needs_sponsorship", "country": "JOB", "when": "now_or_future", "polarity": "positive"}
    asked = []

    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        asked.append([q["label"] for q in questions])
        return {"answers": [{"n": q["n"], "options": {"Yes": "yes", "No": "no"},
                             "meaning": reading if "zorp?" in q["label"] else {"meaning": "unknown"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    monkeypatch.setattr(agent.meanings, "guard", lambda field, proposed: proposed)
    optional = VISA.replace(" REQUIRED", "")
    serve(page, FORM.replace("<button>Submit application</button>", optional))
    first = apply(page, "acme", tmp_path)
    assert (first["outcome"], first["reason"]) == ("ready", None)
    assert page.locator("#question_3").input_value() == ""
    second = apply(page, "globex", tmp_path, no_ai=True)
    assert (second["outcome"], second["reason"]) == ("ready", None)
    assert len(asked) == 1


@pytest.mark.parametrize("location,country", [
    ("United States ", "US"),
    ("San Francisco, CA, US; Seattle, WA, US", "US"),
    ("Austin, TX", "US"),
    ("Remote - United States", "US"),
    ("Toronto, ON, CA", None),
    ("Vancouver, BC, CA", None),
    ("Toronto, CA", None),
    ("San Francisco, CA, US; Toronto, ON, CA", None),
    ("Remote", None),
    ("London, United Kingdom", None),
    ("", None),
])
def test_job_country_is_stated_only_when_every_place_says_it(location, country):
    assert agent.country_of(location) == country


CONSENT = """<label><input type="checkbox" id="consent" required>By checking this box, I consent to Acme processing my data.*</label>
  <button>Submit application</button>"""


def answering(reading):
    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        return {"answers": [{"n": q["n"], "options": {},
                             "meaning": reading if "consent" in q["label"] else {"meaning": "unknown"}}
                            for q in questions]}
    return ask


def test_a_consent_box_is_ticked_however_the_ai_words_its_polarity(page, monkeypatch, tmp_path):
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "privacy_ack", "polarity": None}))
    serve(page, FORM.replace("<button>Submit application</button>", CONSENT))
    end = apply(page, "acme", tmp_path)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert page.locator("#consent").is_checked()


def test_a_refused_reading_of_a_required_question_is_asked_again(page, monkeypatch, tmp_path):
    serve(page, FORM.replace("<button>Submit application</button>", CONSENT))
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "unknown"}))
    assert apply(page, "acme", tmp_path)["outcome"] == "needs_person"
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "privacy_ack", "polarity": "positive"}))
    assert apply(page, "globex", tmp_path)["outcome"] == "ready"


@pytest.mark.parametrize("required,outcome", [(" required", "needs_person"), ("", "ready")])
def test_an_arbitration_box_read_as_privacy_is_never_ticked(page, monkeypatch, tmp_path, required, outcome):
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "privacy_ack", "polarity": "positive"}))
    body = CONSENT.replace(" required", required).replace("processing my data.*", "arbitration of claims" + ("*" if required else ""))
    serve(page, FORM.replace("<button>Submit application</button>", body))
    for company in ("acme", "globex"):  # the second time the reading comes from the cache
        assert apply(page, company, tmp_path)["outcome"] == outcome
        assert not page.locator("#consent").is_checked()
