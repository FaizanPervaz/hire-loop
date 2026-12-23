"""Reading a CV: facts with the CV's own words, nothing legal, nothing the CV does not say. The AI is scripted."""

import json
from pathlib import Path

import pytest

from hireloop import cv
from hireloop.runlog import RunLog

ROOT = Path(__file__).resolve().parents[1]
LINES = ["Alex Invented", "alex.invented@example.com  +1 415 555 0199", "Software Engineer at Made Up Labs, 2022 to now",
         "BSc Computer Science, Imaginary University, 2021", "Skills: Python, SQL"]


def pdf(path, lines):
    """A small real PDF with these lines as its text layer."""
    body = "BT /F1 11 Tf 40 760 Td 14 TL " + " ".join(f"({x}) Tj T*" for x in
                                                      (s.replace("(", r"\(").replace(")", r"\)") for s in lines)) + " ET"
    objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
               "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               f"<</Length {len(body)}>>stream\n{body}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = "%PDF-1.4\n", []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj{obj}endobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offsets)
    out += f"trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF"
    path.write_bytes(out.encode("latin-1"))
    return path


def scripted(monkeypatch, items):
    asked = []

    def ask(**kwargs):
        asked.append(kwargs)
        kwargs["log"].write("ai_call", call_id="c1", purpose=kwargs["purpose"], prompt=kwargs["prompt"],
                            reply="Alex Invented", system=kwargs["system"])
        return {"items": items}

    monkeypatch.setattr(cv.ai, "ask", ask)
    return asked


def item(name, value, quote):
    return {"path": name if "." in name or name == "skills" else f"facts.{name}", "value": value, "quote": quote}


def log_in(tmp_path):
    return RunLog(tmp_path / "runs", site="app", company="cv")


def test_facts_come_back_with_the_words_they_come_from(tmp_path, monkeypatch):
    asked = scripted(monkeypatch, [item("first_name", "Alex", "Alex Invented"),
                                   item("phone", "+1 415 555 0199", "+1  415 555 0199"),
                                   item("years_experience", "3", "2022 to now"),
                                   item("skills", ["Python", "SQL"], "Skills: Python, SQL")])
    log = log_in(tmp_path)
    found = cv.read(pdf(tmp_path / "cv.pdf", LINES), log)
    values = {i["path"]: i["value"] for i in found["found"]}
    assert values == {"facts.first_name": "Alex", "facts.phone": "+1 415 555 0199", "facts.years_experience": 3,
                      "skills": ["Python", "SQL"]} and found["dropped"] == 0
    assert len(asked) == 1 and "Imaginary University" in asked[0]["prompt"]
    written = log.path.read_text(encoding="utf-8")
    assert "Alex" not in written and "ai_call" in written, "the CV is not copied into the log"


@pytest.mark.parametrize("claim", [
    item("city", "Boston", "Boston, MA"),                              # not in the CV
    item("email", "other@example.com", "alex.invented@example.com"),   # value is not what the words say
    item("phone", "+1 415 555 0100", "+1 415 555 0199"),
    item("current_company", "Big Corp", "Made Up Labs"),
    item("facts.citizenship", "US", "Alex Invented"),                  # legal, consent, voluntary: never
    item("work_status.US.authorized", True, "Alex Invented"),
    item("consents.privacy_ack", True, "Alex Invented"),
    item("facts.gender", "male", "Alex Invented"),
    item("first_name", "", "Alex Invented"),
    item("first_name", "Alex", ""),
    item("years_experience", "several", "2022 to now"),
    item("years_experience", True, "2022 to now"),
    item("current_start_month", "Smarch", "2022 to now"),
    item("skills", ["Python", "Rust"], "Skills: Python, SQL"),
])
def test_what_the_cv_does_not_say_is_dropped(tmp_path, monkeypatch, claim):
    scripted(monkeypatch, [claim])
    assert cv.read(pdf(tmp_path / "cv.pdf", LINES), log_in(tmp_path)) == {"found": [], "dropped": 1}


@pytest.mark.parametrize("content", [None, b"not a pdf at all", b""])
def test_a_file_without_text_says_so_and_asks_no_ai(tmp_path, monkeypatch, content):
    asked = scripted(monkeypatch, [])
    path = tmp_path / "cv.pdf"
    path.write_bytes(content) if content is not None else pdf(path, [])
    with pytest.raises(cv.CvError):
        cv.read(path, log_in(tmp_path))
    assert asked == []


@pytest.mark.parametrize("name", ["cv-a-complete", "cv-b-two-columns-no-location", "cv-c-scan-no-text"])
def test_the_invented_cvs(name):
    truth = json.loads((ROOT / "tests" / "data" / "cvs" / f"{name}.json").read_text(encoding="utf-8"))
    path = ROOT / "tests" / "data" / "cvs" / f"{name}.pdf"
    if not truth["has_text_layer"]:
        with pytest.raises(cv.CvError, match="no text"):
            cv.text(path)
        return
    found = " ".join(cv.text(path).split())
    for value in [truth["name"], truth["email"], truth["experience"][0]["employer"], *truth["skills"]]:
        assert value.casefold() in found.casefold(), value
