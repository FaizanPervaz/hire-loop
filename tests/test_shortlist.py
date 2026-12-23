"""The shortlist suggests, never answers, and is the same every time."""

from pathlib import Path

from experiments.shortlist import NOT_OFFERED, SIZE, Examples, shortlist
from hireloop.meanings import KINDS

FILE = Path(__file__).parents[1] / "experiments" / "data" / "wordings-v1.json"
LABELS = {"have you worked at {company} before": "prior_employment", "what is your github": "github",
          "which tool do you like": "custom", "please say more": "unknown", "bad row": "not a meaning"}


def test_the_likely_meaning_comes_first():
    assert shortlist("have you ever worked for {company}", Examples(LABELS))[0] == "prior_employment"


def test_every_meaning_can_be_suggested_by_its_own_name():
    examples = Examples({})
    for meaning in KINDS.keys() - NOT_OFFERED:
        assert shortlist(meaning.replace("_", " "), examples)[0] == meaning


def test_only_listed_meanings_and_never_more_than_asked():
    examples = Examples.load(FILE)
    for key in LABELS:
        got = shortlist(key, examples)
        assert 0 < len(got) <= SIZE and len(set(got)) == len(got)
        assert set(got) <= KINDS.keys() - NOT_OFFERED
        assert shortlist(key, examples, 5) == got[:5]


def test_nothing_alike_gives_nothing():
    assert shortlist("", Examples(LABELS)) == []
    assert shortlist("\u6c49\u5b57", Examples(LABELS)) == []


def test_file_order_does_not_change_the_list():
    turned = dict(reversed(LABELS.items()))
    key = "have you used github at {company}"
    assert shortlist(key, Examples(LABELS)) == shortlist(key, Examples(turned))
