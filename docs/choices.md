# Choices: what this project uses, and what it leaves out

**Used** means the file or run is in this repository. **Planned** means it is designed or being built and proves nothing yet. **No** means we decided against it for this project. Something is left out when it would add cost or risk without a measured gain.

| Topic | Status and where | Why | What would change our mind |
|---|---|---|---|
| Learn once, replay | **Planned.** Design: `systemdesign.md` §5, §10 | This is the goal. Meanings carry over between companies: only 57 of 267 custom questions repeat word for word (`evidence/experiments/reuse_count-…json`) | Similar jobs still needing AI on most runs (E2) |
| Self-healing | **Planned.** `systemdesign.md` §5, §10 | Repair one step, not the whole flow. It shows itself because every fill is read back | Repair costing as much as a first run (E9) |
| Learning from outcomes | **Planned.** `systemdesign.md` §11 | Success, tokens and time per method decide which one is used next. Outcome means "the form was filled correctly"; we do not know who got an interview | Real outcomes from applicants who agree to share them |
| Bandit | **Planned, in training only.** `systemdesign.md` §11 | Choosing between a few methods with a clear success signal is what a bandit is for. It explores on a local form copy | Taking turns doing as well (E10): then the simpler method stays |
| Full reinforcement learning | **No** | Few runs to learn from; no safe place to explore on a live application form; and the same input must give the same path. A learned policy would be harder to explain when a legal answer is wrong | Thousands of recorded runs and a realistic test site |
| Embeddings and vector search | **No** for matching questions. Later for matching people to jobs | A score cannot tell "authorized" from "needs sponsorship". With word overlap, a loose threshold gave 125 correct but 18 wrong legal matches; the safe one gave 88 correct, against 113 for our rules (`evidence/experiments/similarity-…json`). Those are tuning questions; unseen: [PENDING: E7]. We tested word and character overlap, **not** embeddings | Embeddings suggesting candidates that the guard then checks, if that finds more correct matches with no wrong legal one |
| RAG (searching text to put in a prompt) | **No** | The saved knowledge is an exact lookup, then rules. Putting it in a prompt would spend the tokens we want to save | Essay answers that must draw on a long work history |
| Vision model | **No** | Forms carry labels and roles as text, which is cheaper and exact | Unseen links failing because the page cannot be read as text (E12) |
| Multi-agent | **No** in the product. The code was built with a team of AI coding agents | One form is one sequence of steps. More agents mean more model calls and less predictable paths | A step that is truly independent and slow |
| Playwright | **Planned.** Dependency in `pyproject.toml`, base image in `Dockerfile`; browser code not merged | Handles frames, dropdowns and uploads, runs its own browser on a server | A site type it cannot drive |
| Python or TypeScript | **Used: Python 3.12.** `pyproject.toml`, `hireloop/` | Short, readable code that can be changed live. Playwright supports both, so this is a preference and not a performance claim | A web product around it, where one language for both sides helps |
| APIs | **Used.** `hireloop/ai.py`: one function for every AI call. Question set collected from Greenhouse's public API (`tests/data/`) | One replaceable place for the model. It runs through the Claude command line; the direct API route has been tested only against a fake server | |
| Database, Postgres | **No** now | Learned data is one versioned file: easy to read, compare and roll back, and one number fixes what the agent knew | Many users or machines at once. Then Postgres, with profiles kept apart from learned knowledge |
| Cloud and containers | **Planned.** `Dockerfile` exists; no run inside it is recorded yet | The brief wants the agent on a server or in a container. Nothing needs a particular cloud | Many applications in parallel |
| Frontend | **No** | A live token counter in the terminal and raw logs show what is needed | People other than the operator using it, above all to approve answers before sending |
| Logs and monitoring | **Used.** `hireloop/runlog.py`, `hireloop/report.py`; example `runs/20261223T191221Z-experiment-cli-overhead-ba22.jsonl` | Every AI call is logged with all four token types; failed and crashed runs stay in the report | |
| Alerts | **No** | A person watches each run | Unattended runs. First alert: success rate or free-run share dropping for one site type |
| Automatic tests | **Used.** `tests/`, `.github/workflows/tests.yml` | Run on every push | |

**The pattern behind the answers.** Use the simplest thing that can be checked. Spend AI only on what is new, let nothing uncertain answer a legal question, and add machinery when a number shows the need.
