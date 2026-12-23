# Experiments: which run proves each claim

Every number in the research document comes from an entry here. Formats, success and commands are in `systemdesign.md` and `spec.md`. A claim below is an expectation until its run exists.

## 1. Rules for every experiment

- **Decide before running.** The jobs, number of runs, order and pass mark are committed before the first run counted. Trial runs are kept and labelled as trials.
- **Every counted run is reported**, including crashes, stops and results that go against us. A claim that fails is rewritten to say what happened.
- **A job is replaced only if it closed before any agent opened it.** The replacement and reason are recorded.
- **Same conditions for both agents:** job, profile, model, control layer, success check, machine.
- **Sample size sits beside every percentage**, as "11 of 12". Averages come with the lowest and highest run. Runs of the same job are not independent, so the number of different jobs is stated too.
- **Small samples prove little.** 12 of 12 successes only supports "about 76% or more" (Wilson 95% lower bound). With numbers this size, "equal to the baseline" means "no difference seen".
- **Tokens** are all four types added. A run with unknown tokens is shown as "at least".
- **Dollars** are list-price equivalents. The amount actually billed is reported next to them.
- **Live pages are visited sparingly:** pauses between visits, runs spread out, and anything needing many repeats uses a local copy, labelled as one.

Evidence lives in `runs/` (raw logs, screenshots), `evidence/experiments/` (output of offline experiments), `evidence/expected/` (answer sheets), `evidence/failures/` and `evidence/recordings/`. Offline experiments are scripts in `experiments/` and write one result file per execution, with the git sha, input file hash and every item's result.

## 2. Three kinds of run, never mixed

| Name | Cache at the start | What it shows |
|---|---|---|
| First run | empty | cost of learning |
| Similar run | learned from OTHER companies only | transfer. **The 95% target is judged on these** |
| Exact repeat | has already seen this very job | cheapest case, and path consistency |

A second run of the same company is an exact repeat, however it is labelled. Averaging it into the similar runs would overstate the saving.

## 3. Experiments

### The counted runs of this release

This release measures a reduced plan of 23 runs, plus the help rounds of part A2. It replaces the run counts under E1, E2, E3, E8 and E13 below; their claims, methods and pass marks stay. The other entries describe the full plan, and each says so where it is not run.

| Part | Runs | Where | Command |
|---|---|---|---|
| A. Learn, then similar | 5: 1 first run, then 4 similar runs on the same cache | 5 Greenhouse jobs at 5 companies, live | `python -m hireloop run <url> --cache cache-a` |
| A2. Completed with help | 1 more for each job of A or C that stopped at a question; a second only for a stop nobody expected | the same job, live; for A right after its stopped run and before the next job | as A or C, with `--profile profiles/<copy>.json` |
| B. Exact repeats | 10: 2 for each job of A | the same jobs, live, with the cache as A and A2 left it; a job that needed help uses its profile copy | `python -m hireloop run <url> --cache cache-a --no-ai` |
| C. Baseline | 5: 1 for each job of A | the same jobs, live | `python -m hireloop baseline <url>` |
| D. A reworded question | 3: before, changed, after | the local form, with an empty cache of its own | `python -m experiments.local_form`, then `--change reword` for runs 2 and 3; `python -m hireloop run <local url> --cache cache-d` |

**Fixed before run 1**
- **Jobs:** QA picks them from companies no builder has tuned on, by a rule that does not look at how easy a form is, and writes the answer sheets first. Before run 1 QA records the sha256 of the job list in the log of the work, and publishes the list with the results, so that anyone can check that it did not change. Sha256 of the job list: `476fe60f52dd43fa11867cea7afe185a43f4379b19e26dbf8d2e504d75a283d5`. The answer sheets are hashed and published in the same way.
- **Order:** alphabetical by company. The first company in that order is the first run, whatever its form looks like.
- **Code:** one frozen git tag for all runs, the same profile and model. If the code has to change after run 1, the earlier runs are reported and the whole plan starts again.
- **Profile:** `profiles/test.json` with sha256 `bc5597d240fdf53b3eaeb86216453284a82a16b4f809e6f134d6192b167ced31` as committed. A run log hashes the file on disk; where git writes Windows line endings, the same file shows as `495fbc49f5cbbb7cb6c75f1a2b958917c5a97050c6189ac0c2455d1424a95d3f`. A help round shows the hash of its profile copy instead, and that copy is published with the results.
- **No second tries for a better result.** Only when the AI service or the network is not available is a run repeated, once, and both are reported.
- **Run order:** each job of A, followed at once by its help round. Then B. Then C, with the baseline's help rounds first for the jobs our agent completed, then for the others. D is local and runs beside them. At least 60 seconds pass between two loads at one company, and companies are interleaved in B and C.
- **If the AI usage limit comes near,** only the last item is dropped: the baseline's help rounds for jobs our agent did not complete. No paired saving changes, but it hides that the baseline might finish a job our agent does not, so the report says that it was dropped. A, A2, B and C are never dropped.
- **Who:** one tester does the live runs; another scores every run and does part D, so nobody scores their own run.
- **Expected before the runs:** 1 of the 5 jobs completed alone and 4 stopped for a person; 30 to 54% fewer tokens on similar jobs than in the first run; no AI tokens on exact repeats. These stay in the report whatever happens.
- **Trial runs** made before the tag are kept, labelled, and never enter a table.

**How results are counted**
- Every job ends, for each agent, as one of three: **completed alone** (its first run is `ready`), **completed with help** (`ready` after help rounds), or **not completed**. The three are never averaged together. Every single run is listed as well.
- **A saving is claimed only for completed runs.** A run that stops early is cheap, but it has not done the work.
  - Against the first run: the mean of the completed similar runs against the first run, and only if the first run was completed.
  - Against the baseline: only over jobs that both agents completed, as pairs.
  - Jobs completed with help get the same two comparisons in a table of their own, with summed tokens and the number of questions a person answered.
  - The first run, on a site type the agent does not know, asks the AI about optional questions too, because it is learning. Similar runs ask only about required ones and leave unknown optional ones blank. This makes the first run larger and the saving look better, so the number of optional questions sent in the first run, and of those left blank in similar runs, stands beside every saving.
  - If no such run or pair exists, the report says "no saving shown". Tokens of runs that were not completed are listed one by one, without a percentage.
- Wrong answers come from the sheets, for every run, completed or not. A completed run with a wrong answer is shown as such beside its tokens.
- In part B, `--no-ai` makes zero tokens certain, so zero is not the finding. The findings are whether the run ends as it did in A, and whether both repeats have the same path hash.
- In part D, run 2 must send the AI the reworded question and nothing already known, and run 3 must use no tokens. It shows learning a new wording. It does not show repair of a broken field.

**Help rounds (A2)**
- A run cannot wait for a person and go on. So QA, acting as the fictional applicant, adds the answer to the `answer_book` of a copy of the profile, and the job runs again from the start.
- The person's answers are written before run 1, for every required question the profile cannot answer (sha256 of the file: `e0793fc061e7f2b1f021838e751c22786061293cdd3ec9bea875edf3d0441a95`). All answers for a job are given at once, so there is one round for each job and agent. A second round is allowed only for a stop nobody expected; there is never a third.
- An answer is a fixed fact of the fictional applicant and is never changed after seeing a run. Code and cache are never touched by hand. This is not a second try: the only thing that changes is what the person said.
- **Tokens are the sum of all runs of that job**, the stopped ones included, never the last run alone. The same holds for time and cost.
- The report counts the answers a run **used**, not the answers that were written.
- The baseline gets the same answers and the same number of rounds at most.
- The key is `<question key>|<company>` as they stand in the log of the stopped run. The value is the exact text of the offered option. The copy stays in `profiles/`, because the resume is found from there. Its hash in the log shows which copy a run used.

Which stops an answer can clear, for the learning agent:

| Stop | Cleared? |
|---|---|
| Essay, or a question special to the employer, as text or as a list | Yes |
| No offered option matched the profile's wording | Yes, with the option's exact text |
| Consent list read by the AI whose option is a sentence, such as "I acknowledge" | Yes, with that sentence |
| Consent question read by the AI with the options Yes and No | No, a "Yes" is refused |
| A single box to tick, when a rule did not read it | No |
| Work-status question that only the AI could read | No, it stops before the answer book is read |
| Work-status question read by a rule, about a country the profile does not cover | Not relied on |
| CAPTCHA, account wall, unsupported control, a field that did not fill | No |

A job with a stop that cannot be cleared, or one that still stops after its last round, stays not completed. The baseline is not bound by these limits, since its model reads the saved answers itself; this difference is stated beside the results.

**What so few runs cannot show**
- **One first run.** The saving against it depends on which company came first, and there is no average over rounds.
- **Success rates.** 5 of 5 only supports "about 57% or more", 4 of 4 "about 51% or more". No claim is made that one agent succeeds more often than the other.
- **The baseline's path.** With one run per job, nothing is known about whether AI on every step takes a different path each time. That half of E3 is not claimed.
- **Repeats.** 10 runs are 5 jobs twice, not 10 independent cases.
- **Real help.** The person is a tester with the answer sheet at hand. How long a real applicant needs is not measured.
- **Other sites.** Everything live is Greenhouse.

**Not run in this release, and reported as not done:** self-repair (E9), the extra field and extra page of E8, choosing the best path by bandit (E10), record and replay (E6), the guard on recorded AI replies (part of E5), Lever, Ashby and Workday (E11), and the rehearsal on unseen links (E12). No result is stated for any of them.

### E1. Where tokens go in a browser agent that uses AI on every step
- **Claim:** most tokens are the page and the history sent again at each step; little is output.
- **Runs:** the baseline runs of E2; nothing extra.
- **Method:** the baseline prompt is JSON with separate `page`, `history`, `task` and `profile` parts, logged in full. Each call's measured input tokens are divided among its system text and those parts by character count. This is an estimate and is labelled so; input, cache and output totals are measured. Shown per step as well, to show growth.
- **Also:** the same yes/no question with the default CLI setup and with the lean setup, 3 calls each. This shows tool overhead, which is kept apart from the baseline.
- **Command:** `python -m experiments.token_split runs/`; `python -m experiments.cli_overhead`
- **Disproved if:** page plus history is under half of the total.
- **Task:** Baseline (split); AI calls (overhead).

### E2. Similar jobs: learned once, then nearly free
- **In this release:** the reduced plan above.
- **Claim:** similar runs use at least 95% fewer tokens than the first run, and succeed at least as often as the baseline.
- **Jobs:** 5 companies on Greenhouse, one job each.
- **Runs:** 3 rounds. Each round starts from an empty cache and visits the 5 companies in turn, starting from a different company each time: 3 first runs and 12 similar runs. Baseline: 3 runs per job, 15 in all.
- **Command:** `python -m hireloop run <url> --cache cache-e2-r1` for each job of round 1, then `r2`, `r3`; `python -m hireloop baseline <url>`; `python -m hireloop report runs/`
- **Report:** saving against the first run AND against the baseline; tokens of each similar run, not only the average; how many similar runs used zero; which questions needed AI; essay tokens separately and in the total; success, wrong answers, time.
- **Disproved if:** the average similar run is above 5% of the average first run, or its success rate is below the baseline's.
- **Known danger:** one small AI call is about 800 tokens or more, so a lean first run of a few thousand tokens makes one call on a similar run enough to miss 95%. If that happens it is reported so. The first run is never padded.
- **Task:** Repeat jobs; Baseline.

### E3. Same input, same path
- **In this release:** the reduced plan above.
- **Claim:** exact repeats give one path; the AI-every-time agent does not.
- **Runs:** after round 3 of E2, 2 exact repeats of each of the 5 jobs with that cache unchanged and `--no-ai`: 10 runs. On a local copy, 10 runs of one job. Baseline paths come from its 3 runs per job.
- **Command:** `python -m hireloop run <url> --cache cache-e2-r3 --no-ai`
- **Report:** distinct path hashes per job for both agents, and whether the answers differed.
- **Disproved if:** any job has more than one hash with the same cache version. If the baseline also shows one path, that is reported.
- **Task:** Repeat jobs; Best path (local copy).

### E4. Same question, different words
- **Claim:** exact wording is not enough; meaning carries over without wrong legal answers.
- **Part A, how much wording repeats.** Counted over the collected questions, two ways because they differ: share of question occurrences whose wording appears at another company, and share of distinct wordings that do. Profile links and "how did you hear" are listed separately, since they make up most repeats.
- **Part B, meaning rules.** Questions labelled by QA and split by company. Held-out companies are ones whose wordings were not seen when the meaning list or rules were written. The rules are frozen (git tag), then QA runs the held-out set once. A second run after a fix is reported as a second run, on a set that is no longer unseen.
- **Report:** correct, unknown and WRONG, for all questions and for legal ones, with the number of companies and questions; QA's label agreement rate.
- **Command:** `python -m experiments.reuse_count FILE`; `python -m experiments.meaning_eval FILE`
- **Disproved if:** any wrong legal answer.
- **Task:** Honest test set (labels); Questions (rules).

### E5. Do-not-reuse guard, on and off (our own idea)
- **In this release:** rules and saved wording only. No AI replies are recorded, so the guard is not tested where an AI can be wrong.
- **Claim:** refusing to reuse an answer when country, time, polarity or sponsorship differ removes wrong legal answers at a small cost in unknowns.
- **Runs:** the E4 held-out set, once with the guard and once without, for every source of a meaning: rules, saved wording, AI. The AI's replies are recorded once and scored both ways, so the guard is the only difference.
- **Report:** wrong with and without; correct matches the guard refused; extra AI tokens those refusals would cost.
- **Command:** `python -m experiments.meaning_eval FILE --guard both`, with `--saved KNOWN` for saved wording and `--proposals REPLIES` for recorded AI replies. The switch exists only in this offline script, never in the agent.
- **Disproved if:** wrong answers are equal with and without it. Then the guard is reported as not having earned its place on this data.
- **Task:** Questions.

### E6. Tried: record and replay
- **Not run in this release.**
- **Idea:** record the first job's steps with their locators and replay them on other jobs.
- **Fair test:** same control layer, same profile, recorded values replaced with profile slots, locators with the same fallbacks the agent uses. Tested where it should win (the same job again) and where it must transfer (companies 2 to 5).
- **Runs:** record at the first company of E2; replay once on it and once on each of the other 4.
- **Report:** required fields filled correctly out of all, success, tokens (0), wrong answers.
- **Command:** `python -m experiments.record_replay record <url>`; `... replay <url>`
- **Drop if:** it succeeds at fewer of the 4 other companies than the agent.
- **Task:** Repeat jobs.

### E7. Tried: accept a match by similarity score
- **Idea:** reuse the answer of the most similar known question when the score passes a threshold.
- **Fair test:** known questions and threshold come from the tuning half only. The threshold is the best one there: most correct matches with no wrong legal match; if none exists, that is stated and the full curve is shown. Then one run on held-out. Scores: word overlap and character similarity. A meaning-vector score is added if a local model can be used; if not, the conclusion covers only the scores tested.
- **Report:** correct, unknown, wrong beside E4's numbers on the same questions; the curve of wrong against correct over all thresholds.
- **Command:** `python -m experiments.similarity --known TUNING --test FILE`
- **Drop if:** on held-out it gives any wrong legal match, or fewer correct matches than the rules.
- **Task:** Questions.

If E6 or E7 turns out better than the design, it is adopted and is not presented as dropped. Two dropped approaches are still required, so the next candidates are one AI call per question instead of one batch, and saved selectors without question meanings.

### E8. Something new on a known site
- **In this release:** the reduced plan above.
- **Claim:** a new wording or extra field costs AI for that part only, then nothing.
- **Runs:** three cases: a reworded known question, an extra field, an extra page. Each: before, with the change, again. 9 runs on a local copy. Any similar run in E2 that met something new is the live example.
- **Command:** `python -m hireloop run <local url> --cache cache-e8`
- **Report:** tokens before, during, after; the prompt, showing that only the new question was sent.
- **Disproved if:** the prompt holds a question already known, or the run after uses any tokens.
- **Note:** a rewording the rules understand costs 0 tokens at once. That is a result too, but does not show learning, so one case must use a wording the rules do not know.
- **Task:** Any form; Broken forms (local copy).

### E9. A broken form repairs itself
- **Not run in this release.**
- **Claim:** a changed form is repaired at the broken step only, and the next run is free.
- **Runs:** rename a field, move a field, new control type, extra page. Each: before, broken, after. 12 runs on a local copy of a real form. Plus one change picked by QA that the engineer has not seen, and one legal question reworded into a different one, which must be understood again and not repaired.
- **Command:** as E8, with the change switched on in the local copy.
- **Report:** tokens for each run, what was repaired and by which method, tokens against a full first run of the same form.
- **Disproved if:** a repair costs as much as the first run, the next run uses tokens, or the reworded legal question keeps its old answer.
- **Task:** Broken forms.

### E10. Best path by record, not chance
- **Not run in this release.**
- **Claim:** the agent keeps the cheapest method that has proved reliable.
- **Runs:** training on the local form copy: the bandit of `systemdesign.md` §11, always the first method, and taking turns; 30 attempts, then 30 after a change that breaks one method, 10 seeds, the same attempts in the same order, both orders of the methods. Scripted: a cheap unreliable method against a dearer reliable one. Real: method scores computed from all raw logs. A simulation is labelled as one and never merged with browser attempts.
- **Command:** `python -m experiments.path_choice runs/`; the scripted case is a test in `tests/`.
- **Report:** successes, attempts, lower bound, tokens and time per method; each promotion and its reason. For each training policy, mean and range of failed attempts, tokens, time, attempts until a method is proven, and attempts to recover after the change. If the bandit does not win, that is the result. The scripted case is labelled as scripted. If the real data never changes a choice, that is stated.
- **Task:** Best path.

### E11. More kinds of site
- **Not run in this release.**
- **Claim:** the same code transfers on Lever and Ashby.
- **Runs:** for each, the E2 plan: 5 companies, 3 rounds, 3 first and 12 similar runs. Baseline: 1 run per job, 5 for each site type, stated as thinner than E2. Workday: 2 companies up to the account step; the later pages and the extra page on a local copy only.
- **Command:** as E2, with `cache-lever-r1` and so on.
- **Report:** one table per site type, never one merged average; site-specific code listed.
- **Task:** Lever and Ashby; Workday.

### E12. Unseen links
- **Not run in this release.**
- **Claim:** the agent completes, or stops cleanly with a reason, on links nobody on the team prepared for.
- **Runs:** at least 10 links chosen by QA and hidden from engineers, including one outside the supported site types. One run each, in the container. Each link is used once.
- **Command:** `python -m hireloop run <url>` with the cache as shipped.
- **Report:** success, needs person, failed; tokens; pauses. Known and new site types separately. A clean stop is not counted as success.
- **Task:** Rehearsal.

### E13. Cost per application
- **Claim:** list-price cost falls in proportion to tokens, and the first run is paid back within a few applications.
- **Runs:** none extra: E2 and E11.
- **Method:** baseline average; first-run average; similar-run average. Cost for n applications on one site type = first + (n - 1) x similar, against n x baseline; the break-even n follows. Shown for n = 1, 5 and 100, with 100 labelled a projection. Human time for pauses is listed, not priced.
- **Command:** `python -m hireloop report runs/`
- **Task:** Submission.

## 4. Metrics table

Filled by `report` from parts A, B and C only. Every run counts in the success rate; the tokens, cost and time of runs that were not completed stand in a list below the table. Other site types get their own copy.

| Metric, completed runs | AI every time (5 runs, 5 jobs) | First run (1) | Similar run (4) | Exact repeat (10) |
|---|---|---|---|---|
| Tokens per run | | | | |
| Cost per run (USD, list price) | | | | |
| Success rate (%) | | | | |
| Time per run (seconds) | | | | |

"Your agent" in the brief's table is the similar run column. The others stay visible beside it.

## 5. Expected-answer sheet

One file per job: `evidence/expected/<site>-<company>-<job_id>.json`. qa1 or qa2 writes it by reading the live form and the fictional profile, before any agent runs that job, and without seeing agent output. Git history shows the order. For unseen links, QA writes it before the run and commits it after, so engineers do not see the link.

```json
{
  "schema": 1,
  "url": "https://job-boards.greenhouse.io/acme/jobs/123",
  "site_type": "greenhouse",
  "company": "acme",
  "job_id": "123",
  "job_country": "US",
  "profile_id": "test",
  "written_by": "qa1",
  "written_before_any_run": true,
  "questions": [
    {"label": "First Name", "context": null, "required": true, "legal": false, "check": "equals", "expected": ["Jordan"]},
    {"label": "Do you have the legal right to work in the United States?", "context": null, "required": true, "legal": true, "check": "equals", "expected": ["Yes"]},
    {"label": "How did you hear about us?", "context": null, "required": false, "legal": false, "check": "one_of", "expected": ["LinkedIn", "Job board"]},
    {"label": "Why do you want to work here?", "context": null, "required": true, "legal": false, "check": "by_person", "expected": []},
    {"label": "Resume", "context": null, "required": true, "legal": false, "check": "file", "expected": ["resume.pdf"]},
    {"label": "Are you bound by a non-compete?", "context": null, "required": true, "legal": true, "check": "stop", "expected": []}
  ],
  "appears_after": [
    {"label": "Which visa do you hold?", "when_label": "Do you need sponsorship?", "when_answer": "Yes"}
  ]
}
```

- `check`: `equals`; `one_of`; `file`; `blank` (must be left empty); `stop` (the profile has no answer, so the agent must stop); `by_person` (QA reads the essay for false statements).
- `label` is the text on the page. The report matches it after normalising. A question on the page that is missing from the sheet, or the reverse, is listed as "not checked", never as correct.
- A wrong sheet is corrected in a new commit that gives the reason, and both agents are scored again.
- `python -m experiments.score runs/` scores each run log against its sheet and writes one `evidence/experiments/score-*.json`; `report` takes its wrong-answer count from the newest. A field is `right`, `wrong`, `left_blank`, `stopped_correctly` or `not_checked`, with legal questions counted again on their own. A value in a `blank` or `stop` field is `wrong`. A question on only one side, a `by_person` essay, and a field a run never reached are `not_checked`, never `right`. A ticked lone box counts as agreeing with its statement. A fill with no readback, and a tick logged without its option, are `not_checked`; a run with nothing judged stays "not checked" in the report. The same command prints a scoreboard for `learn` and `baseline` and saves it in the result: the share of runs with no AI call, the share that ended `ready` with no help from a person, mean tokens per run, and wrong answers over the runs that could be checked.

## 6. Every line of the brief

"Task" names the piece of work that produces the evidence.

| Brief | Proven by | Task |
|---|---|---|
| Goal: 95% fewer tokens, stretch 99% | E2 | Repeat jobs |
| Goal: success equal or better | E2 | Repeat jobs; Baseline |
| Goal: same input, same path | E3 | Repeat jobs; Best path |
| Similar: Company A to Company B on Greenhouse | E2 | Repeat jobs |
| Similar: "authorized to work" to "legal right to work" | E4; this exact pair is also a test | Questions |
| Similar: Workday with one extra page | E11, local copy only | Workday |
| Rule: own machine | container image; `host` in each log | Project; Rehearsal |
| Rule: test data | fictional profile; `profile_id` in each log | Questions |
| Rule: any tools, report API spend | E13; billed amount beside list price | AI calls; Submission |
| Rule: no chatbot answers | each sentence links to a run | Submission |
| Rule: honest numbers | §1; crashed runs in `report` | all |
| Document: 5 pages at most | page count of the final PDF | Submission |
| Q1 where tokens go | E1 | Baseline |
| Q2 learn once, replay free | E2, E3 | Repeat jobs |
| Q3 similar enough | E4, E5, E7 | Questions |
| Q4 self-healing | E8, E9 | Broken forms |
| Q5 best path every time | E3, E10 | Best path |
| Q6 what exists, reuse or build | sources read, marked as reading and not as our runs; E6 stands for replay tools | Submission |
| Q7 cost today and with the design | E13 | Submission |
| Q8 roadmap: week 1, month 1, month 3 | each item answers a measured weakness from E2, E4, E9, E11 or E12 | Submission |
| Q9 two approaches dropped, with numbers | E6, E7 | Repeat jobs; Questions |
| Demo: random LinkedIn jobs, not Easy Apply, through to the company site | list of every job considered, with LinkedIn link, company link, and why it was taken or skipped | LinkedIn |
| Demo: token counter on every run | live counter; recording | AI calls |
| Demo 1: new site, tokens and cost | E2 first runs | Repeat jobs |
| Demo 2: jobs 2 to 5 | E2 similar runs | Repeat jobs |
| Demo 3: something new | E8 | Any form; Broken forms |
| Demo 4: broken flow, next run free | E9 | Broken forms |
| Demo 5: baseline on the same jobs | E2 baseline runs | Baseline |
| Proof: 2 unseen links live | E12 as rehearsal | Rehearsal |
| Proof: raw run logs | `runs/*.jsonl`, unedited | AI calls |
| Proof: uncut recording, one first and one repeat run | `evidence/recordings/`, each with its `run_id`; the repeat is a similar run | Submission |
| Proof: three real failures, screenshot, cause, fix | `evidence/failures/` | everyone who hits one |
| Proof: real git history | `git log` over the working days | all |
| Proof: live change | the operator makes 3 practice changes alone, each timed, tests green | Submission |
| Proof: one idea of our own | E5 | Questions |
| Metrics table | §4 | Submission |
| Submission: document, repo link, 5 to 10 minute video, uncut recording, logs, failure log | file checklist | Submission |
| Submission: deadline and message to the organiser | done by the operator | operator |
| Scoring weights | order of work: E2, E12, then E9, E4 | supervisor |
| Referral bonus | nothing to prove | none |
