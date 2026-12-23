# hire-loop

Learn a job application form once, repeat it almost free. The agent reads a job application page, fills what it can from a profile, and stops before Submit. Repeat visits to the same kind of form use saved answers instead of AI calls. The final Submit is never pressed.

## Setup

Python 3.12 on Windows (commands below use the Windows venv path; on Linux or macOS use `.venv/bin/python`).

    python -m venv .venv
    .venv/Scripts/python -m pip install -e .[dev]
    .venv/Scripts/python -m playwright install chromium

The profile used in the tests and the local form is `profiles/test.json`: a fictional applicant. Real profiles are not in the repo.

## Tests

    .venv/Scripts/python -m pytest -q

Last local run on this branch: 923 passed in 427 s. The skipped count was not read from that run.

## Commands

Run from the repo root.

| Command | What it does | Run for this README |
|---|---|---|
| `python -m hireloop run <url>` | fills one application, learning as it goes; uses AI for questions it has no saved answer for | yes, with `--no-ai` on the local form |
| `python -m hireloop run <url> --no-ai` | same, but any need for AI fails the run; shows whether a repeat is free | yes |
| `python -m hireloop run <url> --assist` | shows the browser, asks open questions in the terminal, leaves the form open | no (needs a terminal) |
| `python -m hireloop baseline <url>` | AI on every step, no saved answers; the comparison run | no |
| `python -m hireloop report runs` | table from raw run logs | yes |
| `python -m hireloop cache show` | shows the learned data version and its counts | yes |
| `python -m hireloop cache rollback <version>` | returns learned data to an earlier version | no |

Options that apply to `run` and `baseline`: `--cache DIR` (learned data, default `cache`), `--profile FILE` (default `profiles/test.json`), `--headed` (show the browser), `--runs DIR` (raw logs, default `runs`).

### What each command prints

- `run`: one live line with tokens, list-price cost, AI calls and seconds, then a final line: run id, outcome (`ready`, `failed`, `needs_person`), and the reason. Exit code 0 for `ready`, 1 for `failed`, 2 for `needs_person`, 3 for bad usage.
- `report runs`: one row per kind of run (`learn` for the first run on a site, `baseline`), with runs, tokens per run, cost, success, seconds, and wrong answers; then the savings lines (shown as "not available" until both kinds of run exist), path hashes per job, and the runs that did not end ready.
- `cache show`: the learned data version with counts of site types, companies, jobs and questions.

### Local run used for this README

    python -m experiments.local_form            # serves the local form on 127.0.0.1:8765
    python -m hireloop run "http://127.0.0.1:8765/local-copy/jobs/8474208" --no-ai --cache cache-readme --runs runs-readme --profile profiles/test.json

Outcome: `failed`, 0 AI calls, 5 s. The run reported that AI was needed for Country, the U.S. Equal Opportunity section, the Airbnb privacy policy and the non-compete question, and stopped there. `report runs-readme` showed 0/1 success; `cache show` reported version 1 with 1 site type and no companies or questions.

## What it never does

- Press Submit. The run checks the Submit button is reached and not pressed.
- Save work-status, legal, consent, demographic or AI-policy answers.
- Use a CAPTCHA or account wall. It stops and reports them as needing a person.

## Where things are

- Raw run logs: `runs/` (one `.jsonl` per run; never edited).
- Failures, with screenshots and cause and fix: `evidence/failures/failures.md`.
- Report and numbers: `docs/report.md`.
- Learned data: `cache/` by default.

## Known limits

- Counted runs are on this PC, not on a server or in a container. The container job (`Dockerfile`) was not run for this README.
- Only Greenhouse forms have been tested end to end; Lever, Ashby and Workday are not complete.
- A first run on a new site uses AI for every unknown question, so it costs more than a repeat.
- `--assist` needs a terminal; without one it has no effect.
- Demo jobs are not random LinkedIn jobs; the report says which jobs were used.
