"""The person's answer on a card goes into a Yes/No box about a place, whatever an older reading says (ini-51r.46).

From real use: version F read "Are you located in San Francisco, New York or London?" as the current location and
kept that. The choice "Yes" was then compared with the person's city, matched nothing, and their answer on the card
was ignored every time. F, taken from this repository's history, makes the folder here; this checkout runs on it.
The person is invented and lives in Lahore.
"""
import threading
import time
from http.server import ThreadingHTTPServer

import pytest

from tests import app_gate, app_gate_copy
from tests.test_app_gate_oldfolder import NEW, facts, released, with_app

F = "d04ad2b"
QUESTION = "Are you located in San Francisco, New York or London?"
FIELD = ('<div><label id="located-label" for="located">' + QUESTION + '*</label><div class="select__control"><div>'
         '<span class="chosen"></span><input id="located" role="combobox" aria-expanded="false" '
         'aria-controls="located-list" aria-required="true" aria-labelledby="located-label" autocomplete="off">'
         '</div></div><ul id="located-list" role="listbox"></ul></div>\n')
BOX = "combobox('located', ['Yes', 'No'], (o, t) => o.toLowerCase().includes(t), label => label);\n"
PAGE = app_gate_copy.PAGE.replace('<button type="submit">', FIELD + '<button type="submit">').replace(
    "const UPLOADING", BOX + "const UPLOADING")


class WithPlaceBox(app_gate_copy.Copy):
    def do_GET(self):
        if self.path.startswith("/got"):
            return super().do_GET()
        self._send(PAGE % {"countries": '["Pakistan +92", "United States +1"]',
                           "cities": '["Lahore, Punjab, Pakistan"]', "upload": 100, "late": 100}, "text/html")


def settled(api, job):
    for _ in range(150):
        seen = api("GET", f"jobs/{job}")
        if seen["state"] not in ("waiting", "working", "needs_you"):
            break
        time.sleep(2)
    time.sleep(1)
    return seen


def answer_yes(api, run_seen):
    """Answer the card's question with Yes, when it asks. True when it did."""
    asked = [q for q in run_seen["open"] if "San Francisco" in q["label"]]
    if asked:
        api("POST", f"jobs/{run_seen['id']}/answers",
            {"answers": [{"question": asked[0]["question"], "value": "Yes"}]})
        time.sleep(2)
    return bool(asked)


@pytest.mark.parametrize("answered_on_f", [True, False], ids=["answered_on_F", "answered_on_the_new_one"])
def test_the_persons_yes_goes_into_the_place_box(answered_on_f, tmp_path, monkeypatch):
    old_code = released(F, tmp_path / "old")
    home = tmp_path / "home"
    home.mkdir()
    server = ThreadingHTTPServer(("127.0.0.1", 0), WithPlaceBox)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link = lambda n: f"http://127.0.0.1:{server.server_address[1]}/acme/jobs/{n}"
    app_gate.make_cv(tmp_path / "cv.pdf")
    red, seen_on = [], {}

    def box():
        return app_gate_copy.GOT.get("located")

    def old(api, run):
        api("POST", "cv", raw=(tmp_path / "cv.pdf").read_bytes())
        while api("GET", "cv")["state"] == "reading":
            time.sleep(0.5)
        person = facts(old_code)
        person.update({"facts.city": "Lahore", "facts.state": "Punjab",
                       "facts.current_location": "Lahore, Punjab, Pakistan"})
        api("PUT", "profile", {"changes": person})
        app_gate_copy.GOT.clear()
        seen, _ = run(link(1))
        if answered_on_f:  # their answer is given to F, which takes it on that form
            seen_on["asked on F"] = answer_yes(api, seen)
            settled(api, seen["id"])
            seen_on["F box"] = box()

    def new(api, run):
        for visit in (1, 2, 3):
            app_gate_copy.GOT.clear()
            seen, (calls, tokens, purposes) = run(link(visit + 1))
            if visit == 1 and not answered_on_f:  # nothing decided yet: No (they live in Lahore) or asked
                if box() not in (None, "No"):
                    red.append(f"new visit 1, before any answer: {box()!r}")
                seen_on["new card"] = answer_yes(api, seen)
                if not seen_on["new card"]:  # filled No without asking: nothing to answer on, and that is right
                    if box() != "No":
                        red.append(f"new visit 1: the box holds {box()!r} and no card asks")
                    return
                seen = settled(api, seen["id"])
            if box() != "Yes":
                why = [q.get("why") for q in seen["open"] if "San Francisco" in q["label"]]
                red.append(f"new visit {visit}: the box holds {box()!r}, the card says {why}")
            if visit > 1 and (calls or tokens):
                red.append(f"new visit {visit}: {calls} AI calls ({purposes})")

    try:
        monkeypatch.setenv("APP_GATE_PLACE", "current_location")
        with_app(old_code, home, tmp_path / "old.txt", old)
        if answered_on_f:  # control: the folder really holds an answer given on a card
            assert seen_on.get("asked on F") and seen_on["F box"] == "Yes", seen_on
        monkeypatch.setenv("APP_GATE_PLACE", "located_in")  # what a right reading says
        with_app(NEW, home, tmp_path / "new.txt", new)
    finally:
        server.shutdown()
    print(seen_on)
    assert not red, "\n".join(red) + f"\n{seen_on}"
