"""The sentences made from a CV, and what the person changed or struck out (ini-51r.37, arch's rule C)."""

import hashlib
import json

from hireloop import sentences

LINES = [{"n": 0, "text": "Built the booking site", "kind": "job", "not_done": False},
         {"n": 1, "text": "Ran services in Docker", "kind": "job", "not_done": False},
         {"n": 2, "text": "Studied physics", "kind": "education", "not_done": False}]


def cv(folder, content, lines=LINES, made=None):
    (folder / "cv.pdf").write_bytes(content)
    sha = hashlib.sha256(content).hexdigest()
    (folder / "cv.lines.json").write_text(json.dumps({"sha256": sha, "lines": lines}), encoding="utf-8")
    made = made if made is not None else [{"line": 0, "text": "I built the booking site."},
                                          {"line": 1, "text": "I ran services in Docker."}]
    (folder / "cv.sentences.json").write_text(json.dumps({"sha256": sha, "sentences": made}), encoding="utf-8")


def test_made_sentences_are_given_until_one_is_changed_or_struck(tmp_path):
    cv(tmp_path, b"%PDF one")
    assert [(s["line"], s["text"], s["yours"]) for s in sentences.sentences(tmp_path)] == [
        (0, "I built the booking site.", False), (1, "I ran services in Docker.", False)]
    sentences.change(tmp_path, 0, "  I built the site alone.  ")
    sentences.strike(tmp_path, 1, True)
    assert sentences.sentences(tmp_path) == [{"line": 0, "text": "I built the site alone.", "yours": True}]
    assert [(s["line"], s["struck"]) for s in sentences.listed(tmp_path)] == [(0, False), (1, True)]
    sentences.strike(tmp_path, 1, False)
    assert len(sentences.sentences(tmp_path)) == 2


def test_a_new_read_of_the_cv_keeps_what_the_person_did_by_the_words_of_the_line(tmp_path):
    cv(tmp_path, b"%PDF one")
    sentences.change(tmp_path, 0, "I built the site alone.")
    sentences.strike(tmp_path, 1, True)
    moved = [LINES[1] | {"n": 0}, LINES[0] | {"n": 1}]  # the same lines in another order
    cv(tmp_path, b"%PDF two", moved, [{"line": 0, "text": "New words for Docker."},
                                      {"line": 1, "text": "New words for the site."}])
    assert sentences.sentences(tmp_path) == [{"line": 1, "text": "I built the site alone.", "yours": True}]


def test_sentences_of_another_cv_are_no_sentences(tmp_path):
    cv(tmp_path, b"%PDF one")
    (tmp_path / "cv.pdf").write_bytes(b"%PDF another")
    assert sentences.sentences(tmp_path) == [] and sentences.listed(tmp_path) == []


def test_what_cannot_be_is_refused(tmp_path):
    cv(tmp_path, b"%PDF one")
    for line, text in ((9, "x"), (0, ""), (0, "a" * 601)):
        assert sentences.change(tmp_path, line, text) is False
    assert sentences.strike(tmp_path, 9, True) is False
    assert not (tmp_path / "cv.sentences.yours.json").exists()
