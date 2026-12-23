"""The list a person reads at the end of an Assist run: what was filled and what to check."""

from hireloop.summary import lines


def step(kind, target, method, ok=True, **detail):
    return {"event": "step", "kind": kind, "target": target, "method": method, "ok": ok, "detail": detail}


def field(key, meaning, source="rule", answer="profile", value="x", filled=True):
    found = [step("understand", key, source, meaning=meaning), step("answer", key, answer, ok=answer != "skip")]
    if filled is not None:
        found.append(step("fill", key, "set_value", ok=filled, expected=value, actual=value))
    return found


def groups(steps):
    found, title = {}, None
    for line in lines(steps):
        if line.startswith("Test profile"):
            continue
        if line.startswith("  "):
            found[title].append(line.strip())
        else:
            title = line.split(" (")[0]
            found[title] = []
    return found


def test_each_field_is_in_exactly_one_group():
    steps = [step("read", "page", "rule", fields=5),
             *field("first name", "first_name", value="Jordan"),
             *field("zorp", "unknown", "ai", answer="person", value="blue"),
             *field("cover letter", "cover_letter", answer="skip", filled=None),
             *field("why us", "why_company", "ai", value="because"),
             step("stop", "submit", "rule")]
    found = groups(steps)
    assert found["FILLED"] == ["first name: Jordan"]
    assert found["ANSWERED BY YOU"] == ["zorp: blue"]
    assert found["LEFT BLANK"] == ["cover letter"]
    assert found["PLEASE CHECK"] == ["why us: because"]


def test_work_status_consent_saved_readings_and_failed_readbacks_are_to_be_checked():
    steps = [*field("authorized", "work_authorized", value="Yes"),
             *field("privacy", "privacy_ack", value=True),
             *field("saved", "current_title", "cache", value="Engineer"),
             *field("citizen", "citizenship", value="Yes"),
             *field("phone", "phone", value="+1", filled=False)]
    assert groups(steps)["PLEASE CHECK"] == [
        "authorized: Yes", "privacy: ticked", "saved: Engineer", "citizen: Yes", "phone: not filled as intended"]


def test_a_persons_answer_replaces_the_earlier_blank():
    steps = [*field("gender", "gender", answer="skip", filled=None),
             step("answer", "gender", "person"), step("fill", "gender", "check", expected="Woman", actual="Woman")]
    found = groups(steps)
    assert found["ANSWERED BY YOU"] == ["gender: Woman"] and found["LEFT BLANK"] == []


def test_left_open_by_the_person_is_blank_and_done_in_the_browser_is_theirs():
    steps = [step("answer", "a", "skip", ok=False), step("answer", "b", "person")]
    found = groups(steps)
    assert found["LEFT BLANK"] == ["a"] and found["ANSWERED BY YOU"] == ["b"]


def test_two_fields_with_the_same_wording_are_both_listed():
    steps = field("school", "school", value="One") + field("school", "school", value="Two")
    assert groups(steps)["FILLED"] == ["school: One", "school: Two"]


def test_the_list_says_the_profile_is_a_test_profile_and_counts_the_groups():
    text = lines([])
    assert text[-1] == "Test profile: do not submit"
    assert "FILLED (0)" in text and "PLEASE CHECK (0)" in text


def test_the_company_placeholder_is_not_shown():
    assert groups(field("why {company}", "why_company"))["FILLED"] == ["why the company: x"]


def test_a_field_the_person_did_in_the_browser_is_not_judged_by_the_earlier_readback():
    steps = [*field("start date", "start_date", "ai", filled=False), step("answer", "start date", "person")]
    found = groups(steps)
    assert found["ANSWERED BY YOU"] == ["start date"] and found["PLEASE CHECK"] == []


def test_required_blanks_come_first_and_are_marked():
    steps = [step("answer", "nickname", "skip", ok=False, required=False, occurrence=0),
             step("answer", "start date", "skip", ok=False, required=True, occurrence=0)]
    assert groups(steps)["LEFT BLANK"] == ["REQUIRED: start date", "nickname"]


def test_a_persons_answer_lands_on_the_same_wording_and_occurrence():
    def blank(n):
        return [step("understand", "school", "rule", meaning="school"),
                step("answer", "school", "skip", ok=False, occurrence=n, required=True)]

    steps = [*blank(0), *blank(1), step("answer", "school", "person", occurrence=0),
             step("fill", "school", "set_value", occurrence=0, expected="One", actual="One")]
    found = groups(steps)
    assert found["ANSWERED BY YOU"] == ["school: One"] and found["LEFT BLANK"] == ["REQUIRED: school"]


def test_the_pages_own_wording_is_shown_shortened():
    short = step("answer", "key one", "skip", ok=False, label="Why us?", occurrence=0)
    long = step("answer", "key two", "skip", ok=False, label="Please   tell us " + "about yourself " * 12, occurrence=0)
    first, second = groups([short, long])["LEFT BLANK"]
    assert first == "Why us?"
    assert second.endswith("…") and len(second) <= 91 and "  " not in second


def test_a_persons_value_comes_from_memory_not_from_the_log():
    steps = [step("answer", "gender", "person", label="Gender", occurrence=0),
             step("fill", "gender", "check", occurrence=0, expected="your answer")]
    text = lines(steps, {("gender", 0): "Woman"})
    assert "  Gender: Woman" in text
    assert "  gender: your answer" not in text


def test_a_value_given_for_a_field_done_without_a_fill_step_is_shown_too():
    steps = [step("answer", "a", "person", occurrence=1)]
    assert "  a: typed" in lines(steps, {("a", 1): "typed"})


def test_a_saved_answer_is_the_persons_and_says_so():
    steps = [step("answer", "why us", "person", occurrence=0),
             step("fill", "why us", "set_value", occurrence=0, expected="your answer", by="person", saved=True)]
    assert groups(steps, )["ANSWERED BY YOU"] == ["why us: your answer (saved from last time)"]
    assert "  why us: Because (saved from last time)" in lines(steps, {("why us", 0): "Because"})
