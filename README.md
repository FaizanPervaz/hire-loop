# hire-loop

Learn a job application form once, repeat it almost free. The final Submit is never pressed.

## Setup

Python 3.12.

    python -m venv .venv
    .venv/Scripts/python -m pip install -e .[dev]
    .venv/Scripts/python -m playwright install chromium

On Linux or macOS use `.venv/bin/python`.

## Tests

    .venv/Scripts/python -m pytest -q

GitHub Actions runs the same tests on every push.

## Container

    docker build -t hireloop .
