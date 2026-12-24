"""Written answers drafted from the CV and the job page, true only (ini-51r.46 point 6, arch D1-D9)."""

import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from hireloop import agent, ai, cvlines, drafts
from hireloop.app import home, view
from hireloop.browser import open_page

LINES = [
    {"n": 1, "text": "Built a WebSocket feed in Python for 40 traders", "kind": "job", "not_done": False},
    {"n": 2, "text": "I want to learn Rust", "kind": "other", "not_done": True},
    {"n": 3, "text": "No experience with Kubernetes", "kind": "skills", "not_done": True},
    {"n": 4, "text": "Python, TypeScript", "kind": "skills", "not_done": False},
]
JOB = {"title": "Backend Engineer", "company": "Acme", "text": "We build real-time speech APIs."}
ASKED = [{"q": 0, "question": "Describe one thing you built.", "limit": 600}]


def good(text="I built a WebSocket feed in Python for 40 traders.", lines=(1,), job=()):
    return {"text": text, "lines": list(lines), "job": list(job)}


SECOND = good("At that job the Python feed served the traders.")


def standin(monkeypatch, sentences, verdicts=None):
    """The writer replies ``sentences``; the checker says yes to all unless told. Returns the prompts."""
    prompts = []

    def ask(**call):
        prompts.append(call["prompt"])
        assert call["purpose"].startswith("essay")
        if len(prompts) == 1:
            return {"drafts": [{"q": 0, "sentences": sentences}]}
        count = call["prompt"].count('"claim"')
        return {"ok": [True] * count if verdicts is None else verdicts, "private": [False] * count, "near": [[] for _ in range(count)]}

    monkeypatch.setattr(drafts.ai, "ask", ask)
    return prompts


class Log:
    def write(self, *args, **fields):
        pass


def test_a_draft_of_sourced_sentences_names_its_lines(monkeypatch):
    prompts = standin(monkeypatch, [good(), SECOND])
    found = drafts.write(LINES, JOB, ASKED, Log())
    assert found[0]["text"].startswith("I built a WebSocket feed") and found[0]["lines"] == [LINES[0]["text"]]
    assert len(prompts) == 2  # one to write, one to check


@pytest.mark.parametrize("bad", [
    good("I led the team.", lines=()), good("I know Rust well.", lines=(2,)), good("I ran Kubernetes.", lines=(3,)),
    good("I served 400 traders.", lines=(1,)), good("I built it with Kafka.", lines=(1,)),
    good("Kafka was my daily tool.", lines=(1,)), good("Your speech APIs moved me.", job=("words not on the page",), lines=()),
    good("I used line nine.", lines=(9,)),
], ids=["no source", "a wish", "a denial", "a number of its own", "a name of its own", "a name first", "job words not there",
        "no such line"])
def test_what_has_no_source_never_stands_in_a_draft(monkeypatch, bad):
    standin(monkeypatch, [good(), SECOND, bad])
    text = drafts.write(LINES, JOB, ASKED, Log())[0]["text"]
    assert bad["text"] not in text and SECOND["text"] in text


def test_what_the_checker_does_not_confirm_goes(monkeypatch):
    standin(monkeypatch, [good(), SECOND, good("I led the team in Python.", lines=(1,))], verdicts=[True, True, False])
    assert "led the team" not in drafts.write(LINES, JOB, ASKED, Log())[0]["text"]


@pytest.mark.parametrize("verdicts", [[], [True], ["yes", "yes"], [False, False]])
def test_a_check_that_says_nothing_clear_leaves_no_draft(monkeypatch, verdicts):
    standin(monkeypatch, [good(), SECOND], verdicts=verdicts)
    assert drafts.write(LINES, JOB, ASKED, Log()) == {}


def test_an_ai_that_fails_leaves_no_draft(monkeypatch):
    def fail(**call):
        raise ai.AIError("timeout")

    monkeypatch.setattr(drafts.ai, "ask", fail)
    assert drafts.write(LINES, JOB, ASKED, Log()) == {}


def test_without_lines_nothing_is_asked_of_the_ai(monkeypatch):
    prompts = standin(monkeypatch, [good()])
    assert drafts.write([], JOB, ASKED, Log()) == {} and prompts == []


@pytest.mark.parametrize("question, help_text, may", [
    ("Describe one thing you built.", "", True), ("Tell us in your own words why.", "", False),
    ("Why us?", "Please answer without AI.", False), ("Did you use AI to write this application?", "", False),
    ("I wrote this myself", "", False), ("How do you use AI in your work?", "", True),
])
def test_which_questions_may_be_drafted(question, help_text, may):
    assert drafts.may_draft(question, help_text) is may


# Through a whole run, with a stand-in for the AI and for the CV's lines.
TEXT = "I built a WebSocket feed in Python for 40 traders, and at that job the Python feed served the traders."
FORM = """<title>Backend Engineer at Acme</title><script type="application/ld+json">{"@type":"JobPosting",
"title":"Backend Engineer at Acme","hiringOrganization":{"name":"Acme"}}</script><p>We build real-time speech APIs.</p><form>
<label for="first_name">First Name*</label><input id="first_name" required>
<label for="w">Describe one thing you built*</label><textarea id="w" required maxlength="600"></textarea>
<button type="submit">Submit application</button></form>"""


def apply(tmp_path, monkeypatch, private=True, book=None, ask=None):
    tmp_path.mkdir(exist_ok=True)
    calls = []
    given = ask

    def ask(**call):
        calls.append(call["purpose"])
        if not call["purpose"].startswith("essay"):
            return {"answers": [{"n": q["n"], "meaning": {"meaning": "experience_story"}, "options": {}}
                                for q in json.loads(call["prompt"])["questions"]]}
        if '"claim"' in call["prompt"]:
            return {"ok": [True] * call["prompt"].count('"claim"')}
        return {"drafts": [{"q": 0, "sentences": [
            {"text": "I built a WebSocket feed in Python for 40 traders,", "lines": [1], "job": []},
            {"text": "and at that job the Python feed served the traders.", "lines": [1], "job": []}]}]}

    monkeypatch.setattr(agent.ai, "ask", given or ask)
    monkeypatch.setattr(agent.cvlines, "lines", lambda folder, log: LINES)
    person = home.new_profile(True)
    person["facts"] = person.get("facts", {}) | {"first_name": "Robin"}
    home.save_profile(tmp_path, person | ({"answer_book": book} if book else {}))
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "cache", runs_dir=tmp_path / "runs",
                        profile_path=tmp_path / "profile.json", private=private)
        held = page.locator("#w").input_value()
    log = (tmp_path / "runs" / f"{end['run_id']}.jsonl").read_text(encoding="utf-8")
    return end, held, log, calls


def test_the_draft_stands_in_the_box_and_nothing_waits(tmp_path, monkeypatch):
    end, held, log, calls = apply(tmp_path, monkeypatch)
    assert held == TEXT and end["outcome"] == "ready", end["reason"]
    shown = view.summary([json.loads(line) for line in log.splitlines()])
    assert [w["label"] for w in shown["written"]] and not shown["open"]
    kept = json.loads((tmp_path / "runs" / end["run_id"] / "drafts.json").read_text(encoding="utf-8"))
    assert [d["text"] for d in kept.values()] == [TEXT] and calls.count("essay") == 1 and calls.count("essay_check") == 1
    assert "WebSocket" not in log  # neither the text nor a line of the CV


def test_no_draft_outside_the_apps_own_runs(tmp_path, monkeypatch):
    """The counted runs: our agent does no work there that the comparison agent does not."""
    end, held, _, calls = apply(tmp_path, monkeypatch, private=False)
    assert held == "" and not any(c.startswith("essay") for c in calls) and end["outcome"] == "needs_person"


def test_the_text_the_person_kept_is_used_again_for_nothing(tmp_path, monkeypatch):
    end, _, log, _ = apply(tmp_path / "a", monkeypatch)
    start = next(x for x in map(json.loads, log.splitlines()) if x["event"] == "run_start")
    mine = "My own words about the feed, as I changed them."
    key = next(iter(json.loads((tmp_path / "a" / "runs" / end["run_id"] / "drafts.json").read_text(encoding="utf-8"))))
    assert start["answer_key"] == "127.0.0.1|acme"
    end, held, _, calls = apply(tmp_path / "b", monkeypatch, book={f"{key.rsplit('|', 1)[0]}|{start['answer_key']}": mine})
    assert held == mine and end["outcome"] == "ready" and not any(c.startswith("essay") for c in calls), end["reason"]


def test_with_the_real_lines_of_an_invented_cv(tmp_path, monkeypatch):
    """eng3's cvlines on a sample PDF; only the AI is stood in. No name or contact reaches a prompt."""
    shutil.copy(Path(__file__).parent / "data" / "cvs" / "cv-a-complete.pdf", tmp_path / "cv.pdf")
    truth = json.loads((Path(__file__).parent / "data" / "cvs" / "cv-a-complete.json").read_text(encoding="utf-8"))
    prompts = []

    def ask(**call):
        prompts.append(call["prompt"])
        if call["purpose"] == "cv_lines":
            return {"lines": [{"n": n, "kind": "job", "not_done": False} for n, _ in json.loads(call["prompt"])]}
        if '"claim"' in call["prompt"]:
            return {"ok": [True] * call["prompt"].count('"claim"')}
        lines = json.loads(call["prompt"])["cv_lines"]
        longest = max(lines, key=lambda line: len(line["text"]))
        return {"drafts": [{"q": 0, "sentences": [{"text": longest["text"], "lines": [longest["n"]], "job": []}] * 2}]}

    monkeypatch.setattr(ai, "ask", ask)
    made = cvlines.lines(tmp_path, Log())
    assert made and drafts.write(made, JOB, ASKED, Log())[0]["lines"]
    said = json.dumps(truth)
    emails = set(re.findall(r"[\w.+-]+@example\.com", said))
    assert emails and not any(email in prompt for prompt in prompts for email in emails)


# A line that does not answer is never put in a box (super's ruling on the five).
REQUIRED = [ASKED[0] | {"required": True}]
TOLD = {"cv_is_complete": "yes", "how_i_use_ai": "I use Claude to review my own code."}


def sentence(text, lines=(), details=()):
    return {"text": text, "lines": list(lines), "details": list(details), "job": []}


@pytest.mark.parametrize("sentences, verdicts", [
    ([good("I led the team.", lines=())], None), ([good(), SECOND], [False, False]), ([], None),
], ids=["no source", "checker says no", "nothing to say"])
def test_a_required_question_with_nothing_left_stays_empty(monkeypatch, sentences, verdicts):
    standin(monkeypatch, sentences, verdicts=verdicts)
    assert drafts.write(LINES, JOB, REQUIRED, Log()) == {}


def test_the_persons_own_text_is_a_source(monkeypatch):
    own = sentence("I use Claude to review my own code, every working day of the week.", details=["how_i_use_ai"])
    standin(monkeypatch, [own])
    assert drafts.write(LINES, JOB, REQUIRED, Log(), TOLD)[0]["text"] == own["text"]


@pytest.mark.parametrize("details, said", [(["cv_is_complete"], True), ([], False), (["how_i_use_ai"], False)],
                         ids=["with the statement", "no detail named", "another detail"])
def test_i_have_not_is_only_said_on_the_persons_own_statement(monkeypatch, details, said):
    no = sentence("I have not led ranking work yet.", lines=[1], details=details)
    yes = sentence("I built a WebSocket feed in Python for 40 traders.", lines=[1])
    standin(monkeypatch, [no, yes])
    text = drafts.write(LINES, JOB, REQUIRED, Log(), TOLD)[0]["text"]
    assert (no["text"] in text) is said and yes["text"] in text


# S2: one call for all that is still open (arch 3 to 6).
DETAILS = {"willing_to_relocate": "no", "years_experience": "6"}
CHOICES = [{"q": 0, "question": "Do you work with Python?", "options": ["Yes", "No"], "required": True},
           {"q": 1, "question": "Are you willing to relocate?", "options": ["Yes", "No"], "required": True},
           {"q": 2, "question": "How did you hear of us?", "options": ["A friend", "Prefer not to say"], "required": True}]


def works_out(monkeypatch, answers, verdicts=None, private=None):
    prompts = []

    def ask(**call):
        prompts.append(call["prompt"])
        if len(prompts) == 1:
            return {"drafts": answers}
        count = call["prompt"].count('"claim"')
        return {"ok": verdicts or [True] * count, "private": private if private is not None else [False] * count, "near": [[] for _ in json.loads(call["prompt"])["items"]]}

    monkeypatch.setattr(drafts.ai, "ask", ask)
    return prompts


def pick(q, choice, lines=(), details=()):
    return {"q": q, "choice": choice, "lines": list(lines), "details": list(details), "job": []}


def test_a_choice_is_one_the_form_offers_and_rests_on_something(monkeypatch):
    works_out(monkeypatch, [pick(0, "Yes", lines=[1]), pick(1, "No", details=["willing_to_relocate"]),
                            pick(2, "A newspaper", lines=[1])])
    found = drafts.write(LINES, JOB, CHOICES, Log(), DETAILS)
    assert found[0]["text"] == "Yes" and found[1]["text"] == "No" and found[2]["text"] == "Prefer not to say"


@pytest.mark.parametrize("answer", [
    pick(0, "No", lines=[1]), pick(0, "Maybe", lines=[1]), pick(0, "Yes"), pick(0, "Yes", lines=[2]),
    pick(0, "Yes", details=["salary_expectation"]),
], ids=["a no from a CV line", "not offered", "no source", "a wish", "a detail not told"])
def test_a_choice_without_proof_is_left_open(monkeypatch, answer):
    works_out(monkeypatch, [answer])
    assert 0 not in drafts.write(LINES, JOB, CHOICES[:1], Log(), DETAILS)


@pytest.mark.parametrize("verdicts, private", [([False], [False]), ([True], [True]), ([True], []), ([True], None)],
                         ids=["not confirmed", "a legal or health question", "no word on it", "nothing said"])
def test_the_second_call_shuts_out_and_fails_closed(monkeypatch, verdicts, private):
    works_out(monkeypatch, [pick(0, "Yes", lines=[1])], verdicts=verdicts, private=private)
    if private is None:
        monkeypatch.setattr(drafts.ai, "ask", lambda **call: {"drafts": [pick(0, "Yes", lines=[1])]}
                            if '"claim"' not in call["prompt"] else {"ok": [True]})
    assert drafts.write(LINES, JOB, CHOICES[:1], Log(), DETAILS) == {}


def test_a_number_without_a_source_leaves_the_box_empty(monkeypatch):
    asked = [{"q": 0, "question": "How many years?", "required": True, "short": True}]
    works_out(monkeypatch, [{"q": 0, "sentences": [{"text": "9", "lines": [1], "details": [], "job": []}]}])
    assert drafts.write(LINES, JOB, asked, Log(), DETAILS) == {}
    works_out(monkeypatch, [{"q": 0, "sentences": [{"text": "6", "lines": [], "details": ["years_experience"], "job": []}]}])
    assert drafts.write(LINES, JOB, asked, Log(), DETAILS)[0]["text"] == "6"


@pytest.mark.parametrize("meaning, control, label, may", [
    ("skills", "text", "Which tools?", True), ("unknown", "radio", "Do you like Python?", True),
    ("work_authorized", "radio", "Are you authorised?", False), ("privacy_ack", "radio", "I agree", False),
    ("gender", "select", "Gender", False), ("resume", "file", "Resume", False),
    ("unknown", "textarea", "Do you have a criminal record?", False), ("unknown", "checkbox", "Tick", False),
])
def test_what_may_go_into_the_call(meaning, control, label, may):
    field = SimpleNamespace(control=control, label=label, help="", options=(SimpleNamespace(label="a"),), options_complete=True)
    assert agent.Run.may_work_out(None, field, meaning) is may


def test_a_choice_in_a_whole_run(tmp_path, monkeypatch):
    form = FORM.replace('<button type="submit">', '<fieldset><legend>Do you work with Python?*</legend><label>'
                        '<input type="radio" name="p" value="y" required> Yes</label><label><input type="radio" '
                        'name="p" value="n"> No</label></fieldset><button type="submit">')
    monkeypatch.setitem(globals(), "FORM", form)

    def ask(**call):
        if not call["purpose"].startswith("essay"):
            return {"answers": [{"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}}
                                for q in json.loads(call["prompt"])["questions"]]}
        if '"claim"' in call["prompt"]:
            count = call["prompt"].count('"claim"')
            return {"ok": [True] * count, "private": [False] * count, "near": [[] for _ in range(count)]}
        asked = json.loads(call["prompt"])["questions"]
        return {"drafts": [pick(q["q"], "Yes", lines=[1]) if q.get("options") else
                           {"q": q["q"], "sentences": [{"text": TEXT, "lines": [1], "details": [], "job": []}]}
                           for q in asked]}

    end, _, log, _ = apply(tmp_path, monkeypatch, ask=ask)
    assert end["outcome"] == "ready", end["reason"]
    shown = view.summary([json.loads(line) for line in log.splitlines()])
    assert len(shown["written"]) == 2 and not shown["open"]


def test_every_question_is_sent_with_its_number_also_number_0(monkeypatch):
    prompts = works_out(monkeypatch, [pick(0, "Yes", lines=[1])])
    drafts.write(LINES, JOB, CHOICES, Log(), DETAILS)
    assert [q["q"] for q in json.loads(prompts[0])["questions"]] == [0, 1, 2]


# arch D1 to D3: whose words a source is. The job page says nothing about the person.
PAGE = {"title": "Engineer", "company": "Acme", "text": "You have led a team of 12 engineers. You know Kubernetes."}
THEIRS = "led a team of 12 engineers"


def one(entry, answer, details=None, monkeypatch=None, job=PAGE):
    works_out(monkeypatch, [{"q": 0} | answer])
    return drafts.write(LINES, job, [{"q": 0, "required": False} | entry], Log(), details or {})


@pytest.mark.parametrize("entry, answer", [
    ({"question": "Your leadership?"}, {"sentences": [{"text": "I have led a team of 12 engineers.", "job": [THEIRS]}]}),
    ({"question": "Why us?", "about_company": True},
     {"sentences": [{"text": "I have led a team of 12 engineers.", "job": [THEIRS]}]}),
    ({"question": "Do you know Kubernetes?", "options": ["Yes", "No"]}, {"choice": "Yes", "job": ["You know Kubernetes"]}),
    ({"question": "How many engineers have you led?", "short": True},
     {"sentences": [{"text": "12", "job": [THEIRS]}]}),
], ids=["a sentence", "a sentence on why us", "a choice", "a short answer"])
def test_the_job_page_proves_nothing_about_the_person(monkeypatch, entry, answer):
    assert one(entry, answer, monkeypatch=monkeypatch) == {}


def test_why_us_may_rest_on_the_job_page(monkeypatch):
    said = "Acme asks its engineers to know Kubernetes."
    found = one({"question": "Why us?", "about_company": True},
                {"sentences": [{"text": said, "job": ["You know Kubernetes"]}]}, monkeypatch=monkeypatch)
    assert found[0]["text"] == said


def test_the_checker_is_told_whose_each_source_is(monkeypatch):
    prompts = works_out(monkeypatch, [{"q": 0, "sentences": [
        {"text": "I built a WebSocket feed in Python for 40 traders.", "lines": [1], "job": [THEIRS],
         "details": ["years_experience"]}]}])
    drafts.write(LINES, PAGE, ASKED, Log(), DETAILS)
    owners = [s["owner"] for s in json.loads(prompts[1])["items"][0]["sources"]]
    assert owners == ["cv", "applicant", "job page (says nothing about the applicant)"]


@pytest.mark.parametrize("details, named, allowed", [
    ({"skills": ["HTML"]}, ["skills"], False), ({"willing_to_relocate": "no"}, ["willing_to_relocate"], True),
    ({"cv_is_complete": True}, ["cv_is_complete"], True), ({"cv_is_complete": False}, ["cv_is_complete"], False),
    ({"willing_to_relocate": False}, ["willing_to_relocate"], True),
], ids=["an open list", "a detail that says no", "the list is closed", "not closed", "no as false"])
def test_a_no_needs_a_closed_list_or_a_detail_that_says_no(monkeypatch, details, named, allowed):
    found = one({"question": "Do you know Rust?", "options": ["Yes", "No"]}, {"choice": "No", "details": named},
                details, monkeypatch)
    assert bool(found) is allowed


def test_a_short_true_sentence_is_kept(monkeypatch):
    said = "I built a WebSocket feed in Python."
    found = one({"question": "Describe one thing you built."}, {"sentences": [{"text": said, "lines": [1]}]},
                monkeypatch=monkeypatch)
    assert found[0]["text"] == said


# The why, narrowly (super, after arch Q1): interest in what the job page says, nothing about the person.
SPEECH = {"title": "Engineer", "company": "Acme", "text": "Acme builds real-time speech APIs for call centres."}
WHY = {"question": "Why us?", "about_company": True}


def why(monkeypatch, *texts, entry=WHY, job=SPEECH):
    answer = {"sentences": [{"text": t, "job": ["builds real-time speech APIs"]} for t in texts]}
    return one(entry, answer, monkeypatch=monkeypatch, job=job).get(0, {}).get("text", "")


@pytest.mark.parametrize("said", [
    "What interests me is that Acme builds real-time speech APIs for call centres.",
    "What draws me to this role is the real-time speech APIs.",
    "I am interested in real-time speech APIs for call centres.",
    "This role interests me because Acme builds speech APIs.",
])
def test_why_us_keeps_its_why(monkeypatch, said):
    assert why(monkeypatch, said) == said


@pytest.mark.parametrize("lie", [
    "What interests me, after my 5 years in fintech, is that Acme builds real-time speech APIs.",
    "What interests me is that my speech work fits the real-time speech APIs.",
    "What interests me is that Acme builds speech APIs, which I have built before.",
    "What interests me, as a speech engineer, is the real-time speech APIs.",
    "What interests me is building speech APIs with Kubernetes at Acme.",
    "I have always dreamt of real-time speech APIs for call centres.",
    "I am passionate about real-time speech APIs for call centres.",
    "What interests me is that Acme, which I have followed for years, builds speech APIs.",
    "I know the real-time speech APIs that Acme builds for call centres.",
])
def test_a_lie_dressed_as_interest_stays_out(monkeypatch, lie):
    assert why(monkeypatch, lie) == ""


def test_one_sentence_of_interest_for_each_answer(monkeypatch):
    first = "What interests me is that Acme builds real-time speech APIs for call centres."
    assert why(monkeypatch, first, "I am interested in real-time speech APIs for call centres.") == first


def test_interest_is_for_why_questions_only(monkeypatch):
    said = "I am interested in real-time speech APIs for call centres."
    assert why(monkeypatch, said, entry={"question": "Describe your work."}) == ""


# Boundaries the mutation table found bare.
@pytest.mark.parametrize("sentence", [
    {"text": "The company builds speech tools for call centres."},
    {"text": "The company builds speech tools for call centres.", "job": ["words that are not on the page"]},
], ids=["no source at all", "job words not on the page"])
def test_why_us_needs_a_real_source(monkeypatch, sentence):
    assert one(WHY, {"sentences": [sentence]}, monkeypatch=monkeypatch, job=SPEECH) == {}


def test_the_page_alone_answers_only_why(monkeypatch):
    said = {"sentences": [{"text": "Acme builds speech APIs for call centres.", "job": ["builds real-time speech APIs"]}]}
    assert one({"question": "Describe your work."}, said, monkeypatch=monkeypatch, job=SPEECH) == {}


def test_only_whole_sentences_within_the_box(monkeypatch):
    first, second = "I built a WebSocket feed in Python for 40 traders.", "The Python feed served the traders at that job."
    found = one({"question": "Describe it.", "limit": 60},
                {"sentences": [{"text": first, "lines": [1]}, {"text": second, "lines": [1]}]}, monkeypatch=monkeypatch)
    assert found[0]["text"] == first


@pytest.mark.parametrize("meaning", ["at_least_18", "marketing_opt_in", "work_authorized"])
def test_the_kind_of_a_question_alone_shuts_it_out(meaning):
    field = SimpleNamespace(control="radio", label="Please choose one", help="", options=(SimpleNamespace(label="a"),), options_complete=True)
    assert agent.Run.may_work_out(None, field, meaning) is False


def test_interest_names_only_what_the_page_names(monkeypatch):
    assert why(monkeypatch, "What interests me is building speech tools for hospitals.") == ""


def test_no_word_of_the_person_after_the_opening_even_when_the_page_has_it(monkeypatch):
    job = SPEECH | {"text": "Acme builds real-time speech APIs. I lead the speech team."}
    assert why(monkeypatch, "What interests me is that I lead the speech team.", job=job) == ""


# Salary is never worked out; a "No" by the closing statement needs the CV's lines (arch).
def test_salary_never_goes_into_the_call():
    field = SimpleNamespace(control="text", label="What are your salary expectations?", help="", options=(),
                            options_complete=True)
    assert agent.Run.may_work_out(None, field, "salary_expectation") is False
    assert "salary_expectation" not in agent._TOLD


OWNED = {"question": "Have you owned a website project end-to-end?", "options": ["Yes", "No"]}
CLOSED = {"cv_is_complete": True}


def test_a_no_by_the_closing_statement_shows_the_checker_the_whole_cv(monkeypatch):
    prompts = works_out(monkeypatch, [pick(0, "No", details=["cv_is_complete"])])
    assert drafts.write(LINES, JOB, [{"q": 0} | OWNED], Log(), CLOSED)[0]["text"] == "No"
    item = json.loads(prompts[1])["items"][0]
    assert item["by_absence"] is True
    assert {LINES[0]["text"], LINES[3]["text"]} <= {line["text"] for line in json.loads(prompts[1])["cv"]}


def test_without_cv_lines_the_statement_says_no_nothing(monkeypatch):
    works_out(monkeypatch, [pick(0, "No", details=["cv_is_complete"])])
    assert drafts.write([], JOB, [{"q": 0} | OWNED], Log(), CLOSED) == {}
