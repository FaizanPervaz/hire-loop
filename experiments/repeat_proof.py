"""Ten repeats on the local form copy with slowed dropdowns: AI calls and path hash for every run.

    python -m experiments.repeat_proof CACHE_DIR [--profile FILE]

The copy is served as it is, plus a stated job location (the copy shows none) and a delay before each
dropdown opens. The default profile is the test profile plus a person's own answers to the questions whose
options it cannot match. The first run may use the AI. Every run is printed; none is retried.
"""

import argparse
from pathlib import Path

from experiments.local_form import PATH, PORT, render
from hireloop import agent
from hireloop.browser import open_page

URL = f"http://127.0.0.1:{PORT}{PATH}"
OPEN_AT_ONCE = "box.addEventListener('click', open);"
LOCATION = '<div class="job__location">San Francisco, CA, US</div>'


def page_with_delay(delay_ms: int) -> str:
    """The local copy whose dropdowns open after delay_ms."""
    page = render()
    assert OPEN_AT_ONCE in page, "the local form's script changed"
    slow = f"box.addEventListener('click', () => setTimeout(open, {delay_ms}));"
    return page.replace(OPEN_AT_ONCE, slow).replace("</h1>", "</h1>" + LOCATION)


def once(delay_ms: int, cache_dir: str, profile: str) -> dict:
    """One run in a fresh browser."""
    body = page_with_delay(delay_ms)
    with open_page() as page:
        page.route("**/*", lambda route: route.fulfill(body=body, content_type="text/html"))
        return agent.run(page, URL, cache_dir=cache_dir, profile_path=profile, runs_dir="runs")


def main() -> None:
    parser = argparse.ArgumentParser(prog="experiments.repeat_proof")
    parser.add_argument("cache")
    parser.add_argument("--profile", default="experiments/repeat_profile.json")
    args = parser.parse_args()
    ends = []
    for number in range(11):  # the first run, then ten repeats
        delay = 1500 if number % 2 == 0 else 100
        end = once(delay, args.cache, str(Path(args.profile).resolve()))
        print(f"run {number:2} delay {delay:4} ms: {end['outcome']} calls={end['ai_calls']} "
              f"tokens={end['total_tokens']} {end['path_hash'][:19]} {end['reason'] or ''}"[:220], flush=True)
        ends.append(end)
        if number == 0 and end["outcome"] != "ready":
            break
    repeats = ends[1:]
    print(f"repeats: {len(repeats)}, ready: {sum(e['outcome'] == 'ready' for e in repeats)}, "
          f"AI calls: {sum(e['ai_calls'] for e in repeats)}, "
          f"distinct path hashes: {len({e['path_hash'] for e in repeats})}")


if __name__ == "__main__":
    main()
