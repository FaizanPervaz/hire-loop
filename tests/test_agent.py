"""First run and repeat on a local Greenhouse-style form, with the AI stubbed."""

import argparse
import contextlib
import json
from pathlib import Path

import pytest

from hireloop import agent
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.text import normalise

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
        if isinstance(json.loads(kwargs["prompt"]), list):  # the compact call of a known site
            return {"a": [0] * len(json.loads(kwargs["prompt"]))}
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
    kept = json.loads(saved or "{}").get("questions", {}).get("sponsorship zorp", [])
    assert [entry["meaning"]["meaning"] for entry in kept] in ([], ["unknown"])  # never the AI's reading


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


CONSENT = """<label><input type="checkbox" id="consent" required>I consent to the processing of my data for this application.*</label>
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


def test_a_reading_once_bought_is_not_bought_again_even_when_it_was_no_help(page, monkeypatch, tmp_path):
    serve(page, FORM.replace('<input id="question_2">', '<input id="question_2" required>'))
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "unknown"}))
    assert apply(page, "acme", tmp_path)["outcome"] == "needs_person"
    end = apply(page, "globex", tmp_path, no_ai=True)
    assert end["outcome"] == "needs_person" and end["ai_calls"] == 0


@pytest.mark.parametrize("required,outcome", [(" required", "needs_person"), ("", "ready")])
def test_an_arbitration_box_read_as_privacy_is_never_ticked(page, monkeypatch, tmp_path, required, outcome):
    monkeypatch.setattr(agent.ai, "ask", answering({"meaning": "privacy_ack", "polarity": "positive"}))
    body = CONSENT.replace(" required", required).replace("processing of my data for this application.*", "arbitration of claims" + ("*" if required else ""))
    serve(page, FORM.replace("<button>Submit application</button>", body))
    for company in ("acme", "globex"):  # the second time the reading comes from the cache
        assert apply(page, company, tmp_path)["outcome"] == outcome
        assert not page.locator("#consent").is_checked()


SLOW = """<label for="combo">Favourite zorp team*</label>
<div class="select__control"><input id="combo" role="combobox" aria-expanded="false" aria-controls="list" aria-required="true"></div>
<ul id="list" role="listbox"></ul>
<button>Submit application</button>
<script>
  const box = document.getElementById("combo"), list = document.getElementById("list");
  const close = () => { list.innerHTML = ""; box.setAttribute("aria-expanded", "false"); };
  box.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  box.addEventListener("click", () => {
    box.setAttribute("aria-expanded", "true");
    setTimeout(() => {
      list.innerHTML = "";
      for (const text of ["LinkedIn", "Elsewhere"]) {
        const li = document.createElement("li");
        li.setAttribute("role", "option"); li.textContent = text;
        li.onclick = () => {
          const chip = document.createElement("span");
          chip.className = "select__single-value"; chip.textContent = text;
          box.before(chip); close();
        };
        list.append(li);
      }
    }, DELAY);
  });
</script>"""


def test_ten_repeats_with_a_slow_dropdown_take_one_path_and_no_ai(page, monkeypatch, tmp_path):
    asked = []

    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        asked.append(questions)
        return {"answers": [{"n": q["n"], "options": {}, "meaning": {"meaning": "how_heard"}} for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)

    def form(delay):
        serve(page, FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', "")
              .replace("<button>Submit application</button>", SLOW.replace("DELAY", str(delay))))

    form(100)
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    ends = []
    for index in range(10):
        form(1500 if index % 2 else 100)
        ends.append(apply(page, "acme", tmp_path, no_ai=True))
    assert [e["outcome"] for e in ends] == ["ready"] * 10, ends[-1]["reason"]
    assert len({e["path_hash"] for e in ends}) == 1 and len(asked) == 1


def test_a_reading_already_paid_for_is_saved_when_the_run_stops_before_reaching_it(page, monkeypatch, tmp_path):
    asked = []

    def ask(**kwargs):
        questions = json.loads(kwargs["prompt"])["questions"]
        asked.append([q["label"] for q in questions])
        return {"answers": [{"n": q["n"], "options": {},
                             "meaning": {"meaning": "how_heard" if "team" in q["label"] else "unknown"}}
                            for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    serve(page, FORM.replace('<input id="question_2">', '<input id="question_2" required>')
          .replace("<button>Submit application</button>",
                   '<label for="q4">Which zorp team told you?</label><input id="q4"><button>Submit application</button>'))
    assert apply(page, "acme", tmp_path)["outcome"] == "needs_person"
    assert apply(page, "globex", tmp_path)["outcome"] == "needs_person"
    assert len(asked) == 1


def select(ident, label, options, required=" required"):
    items = "".join(f"<option value='{n}'>{text}</option>" for n, text in enumerate(options, 1))
    return f'<label for="{ident}">{label}</label><select id="{ident}"{required}><option value="">Choose</option>{items}</select>'


def posted_by(company):
    """The page's own posting data: the one sure source of a company's name."""
    data = {"@type": "JobPosting", "title": "Posted job", "hiringOrganization": {"name": company}}
    return f'<h1>Posted job</h1><script type="application/ld+json">{json.dumps(data)}</script>'


def with_extra(extra):
    return FORM.replace('<label for="question_2">Zorp preference</label><input id="question_2">', extra)


def counting(monkeypatch, meaning, options):
    asked = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        if isinstance(sent, list):  # the compact call of a known site: [question, choices] pairs, numbers back
            asked.append([question for question, _ in sent])
            return {"a": [0] * len(sent)}
        questions = sent["questions"]
        asked.append([q["label"] for q in questions])
        return {"answers": [{"n": q["n"], "meaning": {"meaning": meaning}, "options": options} for q in questions]}

    monkeypatch.setattr(agent.ai, "ask", ask)
    return asked


def test_options_bought_for_a_rule_question_keep_the_rule_meaning_on_repeats(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "unknown", {"I have": "yes", "Never": "no"})
    serve(page, posted_by("Acme") + with_extra(select("q5", "Have you previously worked for Acme?", ["I have", "Never"])))
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, posted_by("Globex") + with_extra(select("q5", "Have you previously worked for Globex?", ["I have", "Never"]))
          .replace("at Acme", "at Globex"))
    end = apply(page, "globex", tmp_path, no_ai=True)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert page.locator("#q5").input_value() == "2" and len(asked) == 1


def test_a_question_no_option_can_answer_is_bought_only_once(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "current_company", {})
    serve(page, with_extra(select("q6", "Current company", ["A friend", "Elsewhere"], "")))
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    end = apply(page, "globex", tmp_path, no_ai=True)
    assert (end["outcome"], end["reason"]) == ("ready", None) and len(asked) == 1


def test_a_required_unknown_question_the_answer_book_covers_is_bought_only_once(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "unknown", {})
    serve(page, with_extra('<label for="q7">Zorp preference</label><input id="q7" required>'))
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["answer_book"] = {"zorp preference|*run": "Blue"}
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(data), encoding="utf-8")
    ends = [agent.run(page, url("acme"), cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                      profile_path=profile, no_ai=no_ai, lent=True) for no_ai in (False, True)]
    assert [e["outcome"] for e in ends] == ["ready", "ready"], ends[-1]["reason"]
    assert len(asked) == 1


def test_a_stopped_run_keeps_the_job_shape_of_the_good_one(page, calls, tmp_path):
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, FORM.replace('<input id="question_2">', '<input id="question_2"><label for="q8">Blorp code*</label><input id="q8" required>'))
    assert apply(page, "acme", tmp_path)["outcome"] == "needs_person"
    cache = tmp_path / "cache"
    saved = json.loads((cache / "versions" / f"{(cache / 'CURRENT').read_text()}.json").read_text(encoding="utf-8"))
    assert saved["jobs"] and all(job["field_keys"] for job in saved["jobs"].values())


def authorization(first_option):
    return FORM.replace('<option value="1">Yes</option>', f'<option value="1">{first_option}</option>')


def test_a_yes_that_also_claims_future_sponsorship_is_never_picked(page, calls, tmp_path):
    serve(page, authorization("Yes, but I will need sponsorship in the future"))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "needs_person" and "authorized" in end["reason"]
    assert page.locator("#question_1").input_value() == ""


def test_a_yes_whose_every_claim_is_true_is_picked(page, calls, tmp_path):
    serve(page, authorization("Yes, and I will not require sponsorship"))
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    assert page.locator("#question_1").input_value() == "1"


def test_the_command_ends_by_showing_tokens_cost_and_ai_calls(monkeypatch, capsys):
    end = {"run_id": "r1", "outcome": "ready", "reason": None, "ai_calls": 1, "total_tokens": 3468,
           "tokens_known": True, "list_cost_usd": 0.0448, "duration_ms": 28000}
    monkeypatch.setattr(agent, "run", lambda *args, **kwargs: end)
    monkeypatch.setattr(agent, "open_page", lambda **kwargs: contextlib.nullcontext())
    args = argparse.Namespace(url="u", cache="c", profile="p", runs="r", no_ai=False, headed=False)
    assert agent.command(args) == 0
    shown = capsys.readouterr().out
    assert "3468" in shown and "0.0448" in shown and "AI calls 1" in shown


def test_the_test_profile_answers_the_phone_country():
    profile = agent.profiles.load(ROOT / "profiles" / "test.json")
    found = profile.answer(agent.Meaning("phone_country"), agent.job_of(url("acme")))
    assert getattr(found, "canonical", None) == "US"


def test_on_a_known_site_the_ai_is_asked_about_required_questions_only(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, with_extra('<label for="q9">Blorp nickname</label><input id="q9">'
                           '<label for="q10">Which blorp shift?*</label><input id="q10" required>'))
    end = apply(page, "globex", tmp_path)
    assert end["outcome"] == "needs_person" and asked[1] == ["Which blorp shift?*"]
    serve(page, with_extra('<label for="q9">Blorp hobby</label><input id="q9">'))
    assert apply(page, "initrode", tmp_path, no_ai=True)["outcome"] == "ready"


def test_a_file_the_page_holds_but_does_not_name_is_read_back_from_the_input(page, calls, tmp_path):
    serve(page, with_extra('<label for="resume">Resume/CV*</label><input type="file" id="resume" required>'))
    end = apply(page, "acme", tmp_path)
    assert (end["outcome"], end["reason"]) == ("ready", None)


def forgetful(script):
    """The form with a location box that a script empties, and one more field filled after it."""
    body = ('<label for="location_x">Current location</label><input id="location_x">'
            '<label for="after_x">LinkedIn Profile</label><input id="after_x">'
            f'<script>const box = document.getElementById("location_x"); {script}</script>'
            '<button>Submit application</button>')
    return FORM.replace("<button>Submit application</button>", body)


def test_a_box_that_clears_itself_a_second_after_it_is_left_is_named_as_lost(page, calls, tmp_path):
    serve(page, forgetful('box.addEventListener("blur", () => setTimeout(() => box.value = "", 1000));'))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "failed" and not end["success"]["readback_equal"]
    assert end["reason"] == "lost after filling: Current location"
    assert page.locator("#location_x").input_value() == ""


def test_a_box_cleared_once_by_another_field_is_filled_again(page, calls, tmp_path):
    serve(page, forgetful('document.getElementById("after_x").addEventListener("input", '
                          '() => box.value = "", {once: true});'))
    end = apply(page, "acme", tmp_path)
    assert (end["outcome"], end["reason"]) == ("ready", None)
    assert page.locator("#location_x").input_value() == "San Francisco, California, United States"


@pytest.mark.parametrize("label", ["Do you hold a blorp security clearance?", "Blorp ethnicity",
                                   "I agree to the blorp terms", "Are you a blorp government official?"])
def test_a_new_sensitive_question_on_a_known_site_is_never_in_the_call(page, monkeypatch, tmp_path, label):
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, with_extra(f'<label for="q11">{label}*</label><input id="q11" required>'))
    end = apply(page, "globex", tmp_path)
    assert end["outcome"] == "needs_person" and len(asked) == 1


def test_a_run_that_could_not_read_the_form_does_not_make_the_site_known(page, monkeypatch, tmp_path):
    def fail(**kwargs):
        raise agent.ai.AIError("other")

    monkeypatch.setattr(agent.ai, "ask", fail)
    assert apply(page, "acme", tmp_path)["outcome"] == "failed"
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready" and len(asked) == 1


@pytest.mark.parametrize("box,unknown", [
    ('<label for="s">Zorp skills*Required</label><input id="s">', 0),
    ('<input id="s" placeholder="Zorp skills">', 1),
])
def test_success_is_not_claimed_while_a_marked_or_unplaced_field_is_empty(page, calls, tmp_path, box, unknown):
    serve(page, FORM.replace("<button>Submit application</button>", box + "<button>Submit application</button>"))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] != "ready"
    assert not end["success"]["required_filled"] and end["success"]["required_unknown"] == unknown


def test_a_box_that_drops_typed_text_is_learned_as_one_to_pick_from(page, calls, tmp_path):
    place = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))["facts"]["current_location"]
    picker = (ROOT / "tests" / "fixtures" / "place_picker.html").read_text(encoding="utf-8")
    body = f"<script>window.PLACES = {json.dumps([place])};</script><ul>{picker}</ul><button>Submit application</button>"
    serve(page, FORM.replace("<button>Submit application</button>", body))
    first = apply(page, "acme", tmp_path)
    assert (first["outcome"], first["reason"]) == ("ready", None)
    assert page.locator("#selected-location").input_value() == place
    second = apply(page, "globex", tmp_path, no_ai=True)
    assert (second["outcome"], second["reason"]) == ("ready", None)
    methods = [line["method"] for line in read_run(tmp_path / "runs" / f"{second['run_id']}.jsonl")[0]
               if line["event"] == "step" and line["kind"] in ("fill", "rescan") and "location" in line["target"]]
    assert methods == ["type_then_pick"], "picked at once, nothing lost and filled again"


def test_a_work_status_question_bought_on_job_one_costs_nothing_on_job_two(page, monkeypatch, tmp_path):
    """qa2, Lever pair: the AI's reading is not trusted, but the same wording is not paid for again."""
    asked = counting(monkeypatch, "needs_sponsorship", {"Yes": "yes", "No": "no"})
    monkeypatch.setattr(agent.meanings, "guard", lambda field, proposed: proposed)
    serve(page, FORM.replace("<button>Submit application</button>",
                             select("q12", "Zorp sponsorship?", ["Yes", "No"]) + "<button>Submit application</button>"))
    first = apply(page, "acme", tmp_path)
    second = apply(page, "acme", tmp_path)
    assert first["outcome"] == second["outcome"] == "needs_person" and len(asked) == 1
    assert page.locator("#q12").input_value() == ""


def test_a_second_company_on_its_own_address_is_known_by_its_page(page, calls, tmp_path):
    body = ('<script src="https://cdn.hire.test/app.js"></script>'
            '<form id="application-form" action="/postings/1/apply">'
            + "".join(f'<input type="hidden" name="cards[{n}][template]">' for n in range(3))
            + FORM.replace("<form>", "").replace("</form>", "") + "</form>")
    serve(page, body)
    ends = [agent.run(page, address, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                      profile_path=ROOT / "profiles" / "test.json")
            for address in ("https://jobs.acme.test/postings/1", "https://careers.globex.test/postings/2")]
    start = read_run(tmp_path / "runs" / f"{ends[1]['run_id']}.jsonl")[0][0]
    assert start["site_known"] and start["job"]["site_type"] == "jobs.acme.test"


def test_a_known_site_asks_about_only_the_new_question_in_the_compact_form(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, with_extra('<label for="q13">Which blorp shift suits you?*</label><input id="q13" required>'))
    apply(page, "globex", tmp_path)
    apply(page, "globex", tmp_path)  # the same new question again costs nothing
    assert asked[1:] == [["Which blorp shift suits you?*"]]


def test_an_agreement_given_as_yes_and_no_is_answered_from_the_persons_own_yes(page, calls, tmp_path):
    words = "I accept Acme's privacy notice and consent to the processing of my data for this application"
    question = (f'<fieldset><legend>{words}*</legend><label><input type="radio" name="pv" id="pv1" required>Yes</label>'
                '<label><input type="radio" name="pv" id="pv2">No</label></fieldset><button>Submit application</button>')
    serve(page, FORM.replace("<button>Submit application</button>", question))
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["agreed"] = {normalise(words, "Acme"): "2026-01-05"}
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(data), encoding="utf-8")
    end = agent.run(page, url("acme"), cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", profile_path=profile)
    assert end["outcome"] == "ready", end["reason"]
    assert page.locator("#pv1").is_checked() and not page.locator("#pv2").is_checked()


def test_a_second_companys_own_round_two_still_uses_what_the_system_taught(page, calls, tmp_path):
    """qa2: voi was recognised by its page once, and on its next run known by host under its own name."""
    body = ('<script src="https://cdn.hire.test/app.js"></script>'
            '<form id="application-form" action="/postings/1/apply">'
            + "".join(f'<input type="hidden" name="cards[{n}][template]">' for n in range(3))
            + FORM.replace("<form>", "").replace("</form>", "") + "</form>")
    serve(page, body)
    ends = [agent.run(page, address, cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                      profile_path=ROOT / "profiles" / "test.json", no_ai=number > 0)
            for number, address in enumerate(("https://jobs.acme.test/postings/1",
                                              "https://careers.globex.test/postings/2",
                                              "https://careers.globex.test/postings/2"))]
    for end in ends[1:]:
        start = read_run(tmp_path / "runs" / f"{end['run_id']}.jsonl")[0][0]
        assert start["job"]["site_type"] == "jobs.acme.test"
        assert (end["outcome"], end["reason"]) == ("ready", None)


NEW_ONE = '<label for="q13">Which blorp shift suits you?*</label><input id="q13" required>'
NEW_LEGAL = '<label for="q14">Are you a blorp government official?*</label><input id="q14" required>'
USE_AI = "Use AI when it saves me a question"


def person_file(tmp_path, **facts):
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"] |= facts
    path = tmp_path / "person.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def second_run(page, tmp_path, monkeypatch, extra, company="acme", **facts):
    """Learn the site, then meet new questions. Returns (the second end line, the questions sent for it)."""
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, with_extra(extra))
    end = agent.run(page, url(company), cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                    profile_path=person_file(tmp_path, **facts))
    return end, asked[1:]


def test_when_the_person_is_asked_anyway_a_new_question_costs_no_call(page, monkeypatch, tmp_path):
    end, sent = second_run(page, tmp_path, monkeypatch, NEW_ONE + NEW_LEGAL)
    assert sent == [] and "blorp shift" in end["reason"] and "government official" in end["reason"]


def test_the_setting_uses_the_ai_to_save_a_question(page, monkeypatch, tmp_path):
    end, sent = second_run(page, tmp_path, monkeypatch, NEW_ONE + NEW_LEGAL, new_questions=USE_AI)
    assert sent == [["Which blorp shift suits you?*"]] and end["outcome"] == "needs_person"


def test_when_nobody_has_to_be_asked_the_one_short_call_is_made(page, monkeypatch, tmp_path):
    _, sent = second_run(page, tmp_path, monkeypatch, NEW_ONE)
    assert sent == [["Which blorp shift suits you?*"]]


def test_at_a_company_not_seen_before_the_one_call_is_still_made(page, monkeypatch, tmp_path):
    """arch Y4: what it reads serves every later form of that company."""
    _, sent = second_run(page, tmp_path, monkeypatch, NEW_ONE + NEW_LEGAL, company="globex")
    assert sent == [["Which blorp shift suits you?*"]]


def test_a_new_question_the_person_already_answered_is_not_bought(page, monkeypatch, tmp_path):
    asked = counting(monkeypatch, "unknown", {})
    assert apply(page, "acme", tmp_path)["outcome"] == "ready"
    serve(page, with_extra(NEW_ONE))
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["answer_book"] = {f"which blorp shift suits you|{agent.profiles.LENT}": "Early"}
    path = tmp_path / "person.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    end = agent.run(page, url("globex"), cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs", profile_path=path,
                    lent=True)
    assert end["outcome"] == "ready" and len(asked) == 1 and page.locator("#q13").input_value() == "Early"
