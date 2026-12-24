"""arch F1: in the app's folder, with no CV uploaded, a text that once was saved for the CV must not become a file."""
import json
import pytest
from hireloop import agent
from hireloop.app import home as homes
from hireloop.browser import open_page
from tests.test_cv_box import ROOT
from tests.test_cv_box_greenhouse import BOX


@pytest.mark.parametrize("private", [True, False], ids=["the app's run", "a run by hand on that folder"])
def test_without_an_uploaded_cv_nothing_is_sent(tmp_path, private):
    secret = tmp_path / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    folder = homes.resolve(str(tmp_path / "home"))
    data = json.loads((ROOT / "profiles" / "test.json").read_text(encoding="utf-8"))
    data["facts"]["resume"] = str(secret)
    homes.save_profile(folder, data)
    body = BOX.replace("SHOW", "box.innerHTML = '<div>' + name + '</div>'; document.title = 'GOT ' + name;")
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        end = agent.run(page, "http://127.0.0.1:9/apply", cache_dir=folder / "cache", runs_dir=folder / "runs",
                        profile_path=folder / "profile.json", no_ai=True, private=private)
        sent = page.title()
    assert "secret" not in sent and end["outcome"] != "ready", (sent, end["reason"])


def test_the_details_screen_takes_no_text_for_the_cv(tmp_path):
    with pytest.raises(homes.Refused):
        homes.apply(homes.new_profile(True), {"facts.resume": str(tmp_path / "secret.txt")})
