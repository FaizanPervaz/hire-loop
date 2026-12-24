"""A box about the application page's terms alone is ticked on the person's standing yes, and no other box is."""

import pytest

from hireloop import agent, meanings
from hireloop.app import home
from hireloop.browser import open_page
from hireloop.runlog import read_run
from hireloop.text import normalise
from hireloop.types import Field, Meaning
from tests.test_real_person import ROOT


def box(label, help=""):
    return Field(key=normalise(label, "Acme"), label=label, control="checkbox", help=help, required=True)


@pytest.mark.parametrize("label", [
    "I agree to the Terms of Use", "I have read and accept the terms and conditions.*",
    "By checking this box, I agree to Acme's Terms of Service", "I accept the terms of this application",
    "I acknowledge and agree to the website terms of use",
])
def test_a_box_about_the_terms_alone_is_understood(label):
    assert meanings.consent_understood(box(label), "role_terms_ack"), label
    assert meanings.understand(box(label), "Acme") == Meaning("role_terms_ack", polarity="positive")
    assert not meanings.consent_understood(box(label), "privacy_ack")


@pytest.mark.parametrize("label", [
    "I agree to the Terms of Use and Privacy Policy", "I agree to the terms and conditions of employment",
    "I accept the terms of the offer", "I agree to the Terms of Use, including arbitration",
    "I agree to the terms and to receive marketing messages", "I agree to the terms and to a background check",
    "I certify that my answers are true and I accept the terms", "Terms",
])
def test_a_box_that_says_more_or_something_else_is_left(label):
    assert not meanings.consent_understood(box(label), "role_terms_ack"), label
    assert meanings.understand(box(label), "Acme") != Meaning("role_terms_ack", polarity="positive")


def test_the_help_text_counts(tmp_path):
    assert not meanings.consent_understood(box("I agree to the Terms of Use", "They include a waiver."),
                                           "role_terms_ack")


FORM = ('<form><label for="full_name">Full name*</label><input id="full_name" required>'
        '<label><input type="checkbox" id="t" required> I agree to the Terms of Use*</label>'
        "<button>Submit application</button></form>")


@pytest.mark.parametrize("said, ticked", [(True, True), (False, False), (None, False)])
def test_it_is_ticked_only_on_the_persons_yes(tmp_path, said, ticked):
    folder = home.resolve(str(tmp_path / "home"))
    import json

    data = json.loads((ROOT / "tests/data/profiles/full.json").read_text(encoding="utf-8"))
    data["consents"].pop("role_terms_ack", None)
    if said is not None:
        data["consents"]["role_terms_ack"] = said
    home.save_profile(folder, data)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        agent.run(page, "https://jobs.example.test/1", cache_dir=folder / "cache", profile_path=folder / "profile.json",
                  runs_dir=folder / "runs", no_ai=True)
        assert page.locator("#t").is_checked() is ticked
