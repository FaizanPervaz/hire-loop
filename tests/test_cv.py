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
                      "skills": [{"name": "Python", "years": None}, {"name": "SQL", "years": None}]} and found["dropped"] == 0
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


def what_it_says(truth):
    """The reply a correct reading would give for one of the invented CVs, field by field."""
    job, study = truth["experience"][0], truth["education"][0]
    first, last = truth["name"].split()
    said = {"facts.first_name": first, "facts.last_name": last, "facts.full_name": truth["name"],
            "facts.email": truth["email"], "facts.phone": truth["phone"], "facts.current_location": truth["location"],
            "facts.current_title": job["title"], "facts.current_company": job["employer"],
            "facts.current_start_year": job["start"], "facts.current_end_year": job["end"],
            "facts.prior_employers": [job["employer"]], "facts.school": study["school"],
            "facts.degree": study["degree"], "facts.education_start_year": study["start"],
            "facts.education_end_year": study["end"], "facts.languages": truth.get("languages"),
            "skills": truth["skills"]}
    said |= {f"facts.{name}": url for name, url in truth["links"].items()}
    return {path: value for path, value in said.items() if value}


def quoted(text, value):
    """The words of the CV's text layer that hold this value, line breaks and all."""
    first = value[0] if isinstance(value, list) else value
    bare = "".join(text.split())
    if isinstance(value, list) and len(value) > 1:
        return text
    at = bare.casefold().index("".join(str(first).split()).casefold())
    spots = [i for i, c in enumerate(text) if not c.isspace()]
    return text[spots[at]:spots[at + len("".join(str(first).split())) - 1] + 1]


@pytest.mark.parametrize("name", ["cv-a-complete", "cv-b-two-columns-no-location"])
def test_every_fact_of_an_invented_cv_has_a_field_and_is_kept(monkeypatch, tmp_path, name):
    truth = json.loads((ROOT / "tests" / "data" / "cvs" / f"{name}.json").read_text(encoding="utf-8"))
    path = ROOT / "tests" / "data" / "cvs" / f"{name}.pdf"
    said = what_it_says(truth)
    assert set(said) <= set(cv._ALLOWED), "a fact with no field would be asked again"
    text = cv.text(path)
    scripted(monkeypatch, [{"path": p, "value": v, "quote": quoted(text, v)} for p, v in said.items()])
    found = cv.read(path, log_in(tmp_path))
    assert found["dropped"] == 0 and {i["path"] for i in found["found"]} == set(said)
    skills = next(i["value"] for i in found["found"] if i["path"] == "skills")
    assert skills == [{"name": s, "years": None} for s in truth["skills"]], "years not in the CV are not zero"


def test_a_link_broken_over_two_lines_is_read_whole(tmp_path, monkeypatch):
    lines = [*LINES, "https://github.example.com/alex-", "invented"]
    scripted(monkeypatch, [item("github", "https://github.example.com/alex- invented",
                                "https://github.example.com/alex-\ninvented")])
    found = cv.read(pdf(tmp_path / "cv.pdf", lines), log_in(tmp_path))["found"]
    assert [i["value"] for i in found] == ["https://github.example.com/alex-invented"]


def test_the_ai_is_told_what_each_field_means():
    assert "facts.current_company: Current or last employer" in cv.SYSTEM


def test_links_behind_words_are_read_from_the_pdf_and_given_to_the_one_call(monkeypatch, tmp_path):
    truth = json.loads((ROOT / "tests" / "data" / "cvs" / "cv-d-links-and-overlaps.json").read_text(encoding="utf-8"))
    path = ROOT / "tests" / "data" / "cvs" / "cv-d-links-and-overlaps.pdf"
    urls = [link["url"] for link in truth["links_behind_words"]]
    github = urls[1]
    asked = scripted(monkeypatch, [item("github", github, github),
                                   item("website", "https://not-in-the-cv.example.com", github)])
    found = cv.read(path, log_in(tmp_path))
    assert all(url in asked[0]["prompt"] for url in urls)
    assert found["found"] == [{"path": "facts.github", "value": github, "quote": github}]


@pytest.mark.parametrize("uri", ["javascript:alert(1)", "file:///c:/x", "ftp://a.example.com", "data:text/html,x"])
def test_only_web_and_mail_links_are_taken(uri):
    assert not cv._web_link(uri)


def test_every_employer_comes_with_title_and_dates_and_feeds_the_list(monkeypatch, tmp_path):
    truth = json.loads((ROOT / "tests" / "data" / "cvs" / "cv-d-links-and-overlaps.json").read_text(encoding="utf-8"))
    path = ROOT / "tests" / "data" / "cvs" / "cv-d-links-and-overlaps.pdf"
    text = cv.text(path)
    jobs = [{"path": "employment", "value": job, "quote": text} for job in truth["experience"]]
    invented = {"path": "employment", "quote": text,
                "value": {"title": "Chief", "employer": "Imagined Corp", "start": "2010", "end": "2011"}}
    scripted(monkeypatch, [*jobs, invented])
    found = cv.read(path, log_in(tmp_path))
    values = {i["path"]: i["value"] for i in found["found"]}
    assert values["facts.prior_employers"] == [job["employer"] for job in truth["experience"]]
    assert values["facts.employment_history"][:2] == ["Senior Developer, Northwind Example Labs (2021 to 2024)",
                                                      "Contract Engineer, Sample Robotics Co (2023 to 2024)"]
    assert found["dropped"] == 1
