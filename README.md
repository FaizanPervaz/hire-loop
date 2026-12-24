# hire-loop

Learn a job application form once, repeat it almost free. It asks you everything once, at the start. After that it reads a job application page, fills the form from your answers and your CV, works out what is still open, and stops before Submit. It asks nothing in between. It never presses Submit. The job site can already receive your CV, and sometimes some answers, while the form is being filled.

## Start (the app)

1. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
2. Double-click `start-app.cmd`. The first run sets itself up (needs the internet, a few minutes). Your browser opens.
3. Upload your CV (PDF). Check the details the app found. Answer the one list of questions. What you leave out stays empty on forms, and the app names it at the end.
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

Tests: `.venv/Scripts/python -m pytest -q`, or in eight groups (`scripts/test_groups.py`).

## What it never does

- Press Submit. The application is never submitted by the agent.
- Save legal, consent, demographic or AI-policy answers from the AI's reading. Those come from you.
- Get round a CAPTCHA, an account wall or a login. At a check for humans it waits and shows you the page in a window; you answer it, and the same application goes on. At a sign-in it stops and tells you.
- Try again by itself when a site says it has restricted access. It stops and says so.
- Answer about your permission to work, the law, your salary or your consent by itself. Those come from what you said in the list, or the box stays empty and is named.
- Say "No" for you because it found nothing, unless you have said that your CV and skills show everything.
- Convert a salary into another currency.
- Tick "my answers are true" on a form where it wrote or worked out an answer. That box is left for you.
- Send anything to the AI except: your CV's text, for reading; the form's questions that your details do not answer; and, to work out an answer, the lines of your CV without name, contact details and links, some of your details (skills, languages, education, current job and employer, notice period and start, how and where you want to work, the texts you wrote about yourself, and that you called your CV complete), and what the page says about the job. Your answers on permission to work, the law, consent, voluntary questions and salary are not sent. The app listens on 127.0.0.1 only.

## What works

- In trials, forms at Lever, Ashby and Workable, and forms of several pages on our practice portal, were filled to the end. At Greenhouse the one pair run through the app stopped to ask the person.
- The same form a second time needs no AI call: what was worked out is kept on this PC and used again while it is still true (tried on practice forms). Another job at the same company costs AI only for what is new there. After an update of this program a question it had not understood is read once more, so the first visit after it can cost a call.
- Answers you gave are used again at the same company only, and only if the page names the company for certain.
- A form whose fields were moved, renamed or built differently is still filled without AI (practice portal, `evidence/self_healing/`).

All numbers, with their evidence, are in `docs/report.md`. Until the counted runs are made they are trials, and are called so.

## What does not work yet

- **A second company on a system it knows:** no trial was completed.
- **Portals that send each page as you go:** with an invented applicant they stop at the first page, on purpose.
- **Sign-ins and e-mail codes:** these end the run. You can apply on the site yourself.
- **Checks for humans** are shown to you once per application. A site that asks again after that ends the run. A check inside the form ("What is 3 + 4?") is left for you. The window for it was tried on practice pages only, never on a real portal.
- **The city** stays empty on some forms whose box searches while you type; the card says so.
- **The country beside the phone number** may stay empty on forms that write the code first ("+92 Pakistan") and then show only the code.
- **When the AI does not answer** (no internet, a usage limit, signed out), a form on a site it knows is filled from what it knows, and the questions nobody read are named. On a new site the run ends and says why. Run it again later.
- **Some required boxes stay empty**: what neither your answers nor your CV say. The end screen names each one with the reason. You fill them in on the job site.
- **Answers it works out can be wrong.** A second AI call checks each one against your CV and the job page, and they stand on top of the end screen. Read them before you use them.
- **Where the job is** must be plain on the page. If it is not, a question about permission to work that names no country stays empty.
- **Your CV goes to a site once.** If a site loses it afterwards or does not show that it took it, the app does not send it again; it says so and the application is not "ready".
- **SmartRecruiters:** it restricted our network after too much testing, so it is not tested to the end.
- **Completed does not mean correct.** In trials one question was answered wrongly on every Lever form. The cause is fixed; look at the picture of the filled form before you apply.

## Known limits of `run --assist` (the browser window in the terminal run)

- On later pages every value the site chose by itself is named for you to check, also harmless ones. The run is then not "ready".
- What the browser fills in by itself would count as yours. Every run starts with an empty browser profile, so there is normally nothing to fill in.
- With `--home DIR`, the answers you save in the terminal are in `DIR/profile.answers.json`, and "Delete everything" removes them. An earlier version put them into `profiles/test.answers.json` in the program folder instead. If you used `--assist` with `--home` before, delete that file yourself: nothing else removes it, and a run with `--home` does not read it.

## Where things are

- Test and experiment run logs: `runs/` (one `.jsonl` per run, never edited). The app's own run logs: `%LOCALAPPDATA%\hireloop\runs`.
- Failures, with logs and cause and fix: `evidence/failures/failures.md`.
- Numbers and report: `docs/report.md`.
- Learned knowledge and the database: the cache folder and `hireloop.db` in the private folder.

## How it was tested

On one PC, with the practice portal (`experiments/local_portal`) and invented CVs under `tests/data/cvs`. Live job sites were run one at a time, and runs were stopped before Submit. The full test suite is run on this PC in eight groups before a release; GitHub Actions no longer runs. In tests nothing may leave the PC (`hireloop/netguard.py`). The release candidates were checked by QA agents (qa1, qa2) and arch, mostly with scripts, not by a human tester.
