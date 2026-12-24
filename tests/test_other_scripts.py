"""Long answers in any script go in, are read back, saved and found again."""

import json
import unicodedata

import pytest

from hireloop import agent
from hireloop.text import normalise
from tests.test_agent import page  # noqa: F401  (fixtures)

URDU = "میں سافٹ ویئر انجینئر ہوں اور مجھے اِس کام میں بہت دلچسپی ہے۔ " * 60
CHINESE = "我是一名软件工程师，对这项工作非常感兴趣。" * 150
GERMAN = "Über die Jahre habe ich große Systeme für Ärzte gebaut – gründlich und sorgfältig. " * 40
NAME = "Zoë Müller-Łukaszewicz"
JOB = """<script type="application/ld+json">{"@type":"JobPosting","title":"Job at Acme",
"hiringOrganization":{"name":"Acme"}}</script>"""
FORM = """<title>Job at Acme</title>{job}<form><label for="n">First Name*</label><input id="n" required>
<label for="w">Tell us about your zorp*</label><textarea id="w" required></textarea>
<button type="submit">Submit application</button></form>{script}"""


@pytest.mark.parametrize("text", [URDU, CHINESE, GERMAN, "line one\nline two — ٹھیک"], ids=["ur", "zh", "de", "lines"])
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_the_text_goes_in_and_is_read_back_as_the_same_text(page, tmp_path, monkeypatch, text, form):
    monkeypatch.setattr(agent.ai, "ask", lambda **kw: {"answers": [
        {"n": q["n"], "meaning": {"meaning": "unknown"}, "options": {}} for q in json.loads(kw["prompt"])["questions"]]})
    wanted = unicodedata.normalize(form, text.strip())
    name = unicodedata.normalize(form, NAME)
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {},
                                "facts": {"first_name": name},
                                "answer_book": {"tell us about your zorp|127.0.0.1|acme": wanted}},
                               ensure_ascii=False), encoding="utf-8")
    # The page stores what is typed in the composed form, as many sites do.
    script = "<script>document.addEventListener('change', e => { e.target.value = e.target.value.normalize('NFC') })</script>"
    page.route("**/*", lambda r: r.fulfill(body=FORM.format(job=JOB, script=script),
                                           content_type="text/html; charset=utf-8"))
    end = agent.run(page, "http://127.0.0.1:9/j", cache_dir=tmp_path / "c", runs_dir=tmp_path / "runs",
                    profile_path=path)
    assert end["outcome"] == "ready", end["reason"]
    held = page.locator("#w").input_value()
    assert unicodedata.normalize("NFC", held) == unicodedata.normalize("NFC", wanted)


def test_the_same_words_make_the_same_key_however_they_are_composed():
    label = "Warum möchten Sie für uns arbeiten? کیوں"
    assert normalise(unicodedata.normalize("NFD", label), "") == normalise(unicodedata.normalize("NFC", label), "")


@pytest.mark.parametrize("text", [URDU, CHINESE, GERMAN], ids=["ur", "zh", "de"])
def test_the_app_saves_and_finds_a_long_answer(tmp_path, text):
    from hireloop.app import home

    home.save_profile(tmp_path, home.new_profile(True) | {"answer_book": {"k|h|acme": text}})
    assert home.load_profile(tmp_path)["answer_book"]["k|h|acme"] == text
