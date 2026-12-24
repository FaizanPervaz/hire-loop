# hire-loop

Learn a job application form once, repeat it almost free. The agent reads a job application page, asks you only for what your CV and your answers do not say, fills the form, and stops before Submit. It never presses Submit. The job site can already receive your CV, and sometimes some answers, while the form is being filled.

## Start (the app)

1. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
2. Double-click `start-app.cmd`. The first run sets itself up (needs the internet, a few minutes). Your browser opens.
3. Upload your CV (PDF). Check the details the app found. Answer what it asks. Anything you leave out stays "not answered".
4. Paste a job link. Watch it. Results show how each job went.

Details are in `START.md`. Your details, CV and history are kept in the folder `%LOCALAPPDATA%\hireloop`.

## Command line (for testers)

    python -m venv .venv
    .venv/Scripts/python -m pip install -e .[dev]
    .venv/Scripts/python -m playwright install chromium
    .venv/Scripts/python -m hireloop app                  # the app
    .venv/Scripts/python -m hireloop run <url>            # one job, from a terminal
    .venv/Scripts/python -m hireloop report runs          # table from raw logs
    .venv/Scripts/python -m hireloop cache show           # what has been learned

Tests: `.venv/Scripts/python -m pytest -q`. CI splits them into eight groups (`scripts/test_groups.py`).

## What it never does

- Press Submit. The application is never submitted by the agent.
- Save legal, consent, demographic or AI-policy answers from the AI's reading. Those come from you.
- Use a CAPTCHA, an account or a login. It stops and tells you.
- Send your details anywhere but the job site you chose, and the app listens on 127.0.0.1 only.

## What works, and with what numbers

Numbers are from the runs on the bead, not re-measured for this README.

- Greenhouse, Lever, Ashby: first run with AI, then repeats with 0 AI calls and 0 tokens on the same kind of form (qa2 round 2: Workable first run 3080 tokens, repeat 0; Lever 3434 to 0, not counted because both runs stopped for a person).
- Teamtailor and SmartRecruiters: not finished. Personio: a repeat failed after five fills in one run (frame detached), not a saving.
- Workday: stops at the account wall.

## What does not work yet

- A required question the agent cannot read stops the run for you. That is by design, but some portals still need several rounds.
- The CV's links and some employers can be lost when the text layer wraps a line.
- The per-job count of AI calls on a first run is high; the saving only starts on the second job on the same kind of site.

## Where things are

- Raw run logs: `runs/` (one `.jsonl` per run, never edited).
- Failures, with logs and cause and fix: `evidence/failures/failures.md`.
- Numbers and report: `docs/report.md`.
- Learned knowledge and the database: the cache folder and `hireloop.db` in the private folder.

## How it was tested

On one PC, with the practice portal (`experiments/local_portal`) and invented CVs under `tests/data/cvs`. Live job sites were run one at a time, and runs were stopped before Submit. GitHub Actions ran the test groups on each push; the release candidates were checked by hand by two QA pairs.
