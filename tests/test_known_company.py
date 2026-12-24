"""arch Y4: the person is asked instead of a call only at a company seen before (ini-51r.43).

The visa question is never sent to the AI, so the person is asked it anyway; the other one is new and harmless.
"""

import json

import pytest

from hireloop import agent
from hireloop.browser import open_page

@pytest.mark.parametrize("second,called", [("beta", True), ("alpha", False)])
def test_only_at_a_company_already_known_a_new_question_waits_for_the_person(tmp_path, monkeypatch, second, called):
    """The person is asked something anyway. At a NEW company the one short call is still made: what it reads
    serves every later form. At the same company it is not."""
    asked = []

    def ask(**kwargs):
        sent = json.loads(kwargs["prompt"])
        asked.append(sent)
        return {"a": [0] * len(sent)} if isinstance(sent, list) else {"answers": []}
    monkeypatch.setattr(agent.ai, "ask", ask)
    data = {"schema": 1, "id": "me", "fictional": True, "work_status": {}, "consents": {}, "answer_book": {},
            "facts": {"first_name": "Robin"}}
    (tmp_path / "p.json").write_text(json.dumps(data), encoding="utf-8")

    def form(*labels):
        boxes = "".join(f'<label for="q{n}">{x}*</label><input id="q{n}" required>' for n, x in enumerate(labels))
        return ('<form><label for="first_name">First name*</label><input id="first_name" required>'
                f"{boxes}<button>Submit application</button></form>")
    with open_page() as page:
        for company, job, body in (("alpha", 1, form("Favourite tool")),
                                   (second, 2, form("Would you need a visa for Canada", "Which blorp shift suits you?"))):
            asked.clear()
            page.unroute_all()
            page.route("**/*", lambda route, _request, body=body: route.fulfill(body=body, content_type="text/html"))
            agent.run(page, f"https://jobs.lever.co/{company}/{job}/apply", cache_dir=tmp_path / "c",
                      runs_dir=tmp_path / "r", profile_path=tmp_path / "p.json")
    assert bool(asked) is called
