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
- Send anything to the AI except: your CV's text, once, for reading; and the form's questions that your details do not answer. Your legal and consent answers are never taken from the AI. The app listens on 127.0.0.1 only.

## What works, and with what numbers

Every number below comes from trial runs, not from counted runs. Trials were run by the team to test the app; none of them is a counted result for the operator's brief. Numbers are as the trials logged them, not re-measured for this README.

- Trial: Workable, qa2 round 2: 3080 tokens on the first run, 0 on a repeat run (one trial pair).
- Trial: Lever, qa2 round 2: 3434 tokens to 0, not counted by the trial, because both runs stopped for a person.
- Trial: Greenhouse, a repeat of the same job at Pinterest made 0 AI calls (qa1 trial).
- Trial: practice portal, a second role on the same portal used 72 to 74 percent less AI than the first (qa1 trial), not 95 percent.
- Trial: the recording take1 (kept, failed): two jobs on the practice portal, both ended not finished. It is not a result.
- Ashby: no trial pair on main.

## What does not work yet

- A required question the agent cannot read stops the run for you. That is by design, but some portals still need several rounds.
- A CV's link that breaks over two lines was lost before commit d864188 (fixed on main, passed by qa1).
- The per-job count of AI calls on a first run is high; the saving only starts on the second job on the same kind of site.

## Where things are

- Test and experiment run logs: `runs/` (one `.jsonl` per run, never edited). The app's own run logs: `%LOCALAPPDATA%\hireloop\runs`.
- Failures, with logs and cause and fix: `evidence/failures/failures.md`.
- Numbers and report: `docs/report.md`.
- Learned knowledge and the database: the cache folder and `hireloop.db` in the private folder.

## How it was tested

On one PC, with the practice portal (`experiments/local_portal`) and invented CVs under `tests/data/cvs`. Live job sites were run one at a time, and runs were stopped before Submit. GitHub Actions ran the test groups on each push, where billing allowed. The release candidates were checked by QA agents (qa1, qa2) and arch, mostly with scripts, not by a human tester.
