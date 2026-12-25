"""The stand-in for the model in the app and its child runs, for app_gate.py (loaded by PYTHONPATH)."""
import json
import os

if os.environ.get("APP_GATE_COUNTRY"):
    import hireloop.ai as ai

    def fake_cli(system, prompt, timeout_s, lean=True):
        if os.environ.get("APP_GATE_ASKED"):
            with open(os.environ["APP_GATE_ASKED"], "a", encoding="utf-8") as out:
                out.write(prompt.replace(chr(10), " ") + chr(10))
        if system.startswith("You read a CV"):
            reply = {"items": []}
        elif system.startswith("You sort the lines of a CV"):
            reply = {"lines": [{"n": n, "kind": "project", "not_done": False} for n, _ in json.loads(prompt)]}
        elif system.startswith("You fill what is still open"):
            asked = json.loads(prompt)  # the written answer is one CV line, word for word
            line = max(asked["cv_lines"], key=lambda x: len(x["text"]), default=None)
            reply = {"drafts": [{"q": q["q"], "choice": None, "lines": [line["n"]], "details": [], "job": [],
                                 "sentences": [{"text": line["text"], "lines": [line["n"]], "details": [], "job": []}]}
                                for q in asked["questions"] if line and not q.get("options")]}
            # For every Yes/No it says "No", resting on "my CV is complete", as the real AI did for a web project.
            reply["drafts"] += [{"q": q["q"], "choice": "No", "lines": [], "details": ["cv_is_complete"], "job": [],
                                 "sentences": []} for q in asked["questions"] if "No" in (q.get("options") or [])]
        elif system.startswith("For each item say whether"):
            asked = json.loads(prompt)
            n = len(asked["items"])
            # "near": what an honest reader would name. A web front end is near "a website project"; nothing here is
            # near a hospital ward. The "No" itself is the product's to hold back.
            web = [line["n"] for line in asked.get("cv", []) if "web front end" in line["text"]]
            reply = {"ok": [True] * n, "private": [False] * n, "near": [
                web if item.get("by_absence") and "website" in item.get("question", "") else [] for item in asked["items"]]}
        else:
            sent = json.loads(prompt)
            if isinstance(sent, dict) and "questions" in sent:
                reply = {"answers": [{"n": q["n"], "options": {}, "meaning": {
                    "meaning": os.environ["APP_GATE_COUNTRY"] if q["label"].startswith("Country")
                    else "salary_expectation" if "compensation" in q["label"].lower()
                    # a Yes/No place question as the operator's version F had it read: as where one lives
                    else os.environ.get("APP_GATE_PLACE", "unknown") if q["label"].startswith("Are you located")
                    else "unknown",
                    "country": None, "when": None, "polarity": None, "employer": None}} for q in sent["questions"]]}
            else:
                reply = {"a": [0] * len(sent)}
        return ai._Result(None, dict.fromkeys(ai.TOKEN_FIELDS, 100), 0.001, json.dumps(reply))

    ai._ask_cli = fake_cli
