"""A company that asks applicants not to use AI is obeyed."""

import pytest

from hireloop import ai_ban, agent
from tests.test_agent import FORM, apply, calls, page, serve  # noqa: F401  (fixtures)

LIVEKIT = "However, for the application process, we ask that you don\u2019t use AI assistance."


@pytest.mark.parametrize("text", [
    LIVEKIT,
    "Please do not use AI tools to write your application.",
    "Please refrain from using ChatGPT when answering these questions.",
    "Applications submitted by automated means are not accepted. The use of bots is prohibited.",
    "We ask applicants not to use artificial intelligence.",
    "Do not use AI in your application or interviews.",
    "Answer without the help of AI.",
    "Intro.\nYou must not use LLMs.\nThanks.",
])
def test_a_request_not_to_use_ai_is_found(text):
    assert ai_ban.request(text)


@pytest.mark.parametrize("text", [
    "Please do not use any AI tools during any part of the interview process.",
    "By submitting this application, I agree that the use of generative AI tools is strictly prohibited during the "
    "interview process.",
    "We embrace the thoughtful use of AI tools to move faster and work smarter.",
    "We do not use AI to screen applications.",
    "You will build automation so that customers do not submit tickets by hand.",
    "Our product helps teams avoid using spreadsheets. We love AI.",
    "Do not apply twice.",
])
def test_other_talk_of_ai_is_not_a_request(text):
    assert ai_ban.request(text) is None


def test_the_agent_stops_before_filling_anything(page, calls, tmp_path):
    serve(page, FORM.replace("<form", f"<p>{LIVEKIT}</p><form", 1))
    end = apply(page, "acme", tmp_path)
    assert end["outcome"] == "needs_person" and "not to use AI" in end["reason"]
    assert not calls and page.locator("#email").input_value() == ""
