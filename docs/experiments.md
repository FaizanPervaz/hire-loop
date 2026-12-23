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

### The counted runs

Runs are counted per part. A part starts only when its code is on main, has passed QA, and is frozen under one git tag with one profile. A part that is not ready is not run and is reported as not done.

| Part | What | Runs | Entry |
|---|---|---|---|
| P | pairs: a first job on a site, then a second, different job on the same site | 2 for each pair, at least 8 pairs on S1 and 6 on S2 | E15 |
| A | Greenhouse, 5 companies, 3 rounds, each from an empty cache | 15: 3 first runs, 12 similar runs | E2 |
| B | exact repeats after the last round, `--no-ai` | 10 live, 10 on a local copy | E3 |
| C | baseline on the same jobs | 15: 3 per job | E1, E2, E3 |
| D | something new on a known form, local copy | 9 | E8 |
| E | a broken form repairs itself, local copy | 14 | E9 |
| F | Lever, then Ashby | 15 each, baseline 5 each | E11 |
| G | links nobody prepared for | at least 10 | E12 |
| H | record and replay | 1 recording, 5 replays | E6 |
| I | training attempts for the best method, local copy | see entry | E10 |

If time or the AI usage limit runs short, parts are given up from the bottom, except that P and G are never given up. Within a part nothing is left out. A, B and C with one round instead of three are the smallest plan that still says something; if it comes to that, the report says so before any number.

**This plan was changed on 24 December 2026, before any counted run existed.** Part P was added and put first, because the goal was stated more exactly: on any job site, the second application uses at least 95% fewer tokens than the first. Until then the plan judged only companies the agent had never seen, on one system. That stricter question stays, as S2 and as part A; the easier one, S1, stands beside it under its own name. Nothing was removed.

**Fixed before the first run of a part**
- **Jobs:** QA picks them from companies no builder has tuned on, by a rule that does not look at how easy a form is, and writes the answer sheets first. The sha256 of the job list, of the sheets and of the person's answers are published here before the first run, and the files themselves after the last. A change of the profile changes right answers, so the sheets are gone over again and get new hashes. If anything from a sealed job became known to a builder and led to a fix, the job is replaced and the report says why.
- **Order:** alphabetical by company in round 1; round 2 starts at the second company and round 3 at the third.
- **Code:** if it has to change after the first run of a part, the earlier runs are reported and that part starts again.
- **No second tries for a better result.** Only when the AI service or the network is not available is a run repeated, once, and both are reported.
- **Who:** one tester does the live runs, another scores them. At least 60 seconds pass between two loads at one company.
- **Expected results** are written down here before the first run and stay in the report whatever happens.
- **Trial runs** made before the tag are kept, labelled, and never enter a table.

**With the person: `--assist`**
- The agent's live runs of parts A, F and G use `--assist`. The agent fills what it can, asks all open questions together, and goes on in the same browser. One run therefore shows both what it does alone and what it does with help; nothing is run twice.
- A tester plays the fictional applicant, with answers written before the first run. An answer that was not foreseen is a made-up but fixed fact, noted at once and used unchanged from then on. A statement that cannot be true when an agent fills the form is not made, and the job stays not completed.
- The private answers file starts empty in every round, so an answer from one round never makes the next one look better. In part B it is the one from the last round, because a real person would have it too.
- The baseline has no such mode. It gets the person's answers in its profile from the start. That favours the baseline, and the report says so.

**How results are counted**
- Every job ends as one of three: **completed alone** (`ready`, no question asked), **completed with help** (`ready`, with the number of answers), or **not completed**. They are never averaged together. Every single run is listed.
- **Two different zeros.** "0 AI tokens" is counted over all similar runs. "0 AI tokens and completed alone" is the goal. A question handed to the person costs no tokens and is never presented as something the agent learned.
- **A saving is claimed only for completed runs**, and shown separately for those completed alone and with help: against the first runs, and against the baseline over jobs that both completed. If there is no such run, the report says "no saving shown".
- The first run asks the AI about optional questions too, because it is learning; similar runs leave unknown optional ones blank. The number of both stands beside every saving.
- Learning outside an application, such as reading public forms beforehand, is a cost of its own line. It is never added to a first run and never called transfer.
- Wrong answers come from the sheets, for every run. Answers the person gave are checked too, and counted apart from the agent's.
- Seconds per run leave out the time spent waiting for the person, which is shown beside them.
- In part B, `--no-ai` makes zero tokens certain, so zero is not the finding. The findings are whether the run ends as before and whether the path hash is the same.

**Coverage without any run.** `forms finishing alone with 0 AI calls` is computed from public question lists through the agent's own rules, profile and option matching. It is a planning number for the 25 tuning companies, on two fixed sets: the jobs the rules were written on, and one US software engineering job per company. It is always given for both, called an estimate, and never mixed with runs.

**What these runs cannot show**
- 12 of 12 only supports "about 76% or more", and the 12 are 5 jobs, not 12 independent cases.
- The person is a tester with the answers at hand. How long a real applicant needs is not measured.
- Repair, new questions and training are shown on a local copy, because a company's site cannot be changed.

### E1. Where tokens go in a browser agent that uses AI on every step
- **Claim:** most tokens are the page and the history sent again at each step; little is output.
- **Runs:** the baseline runs of E2; nothing extra.
- **Method:** the baseline prompt is JSON with separate `page`, `history`, `task` and `profile` parts, logged in full. Each call's measured input tokens are divided among its system text and those parts by character count. This is an estimate and is labelled so; input, cache and output totals are measured. Shown per step as well, to show growth.
- **Also:** the same yes/no question with the default CLI setup and with the lean setup, 3 calls each. This shows tool overhead, which is kept apart from the baseline.
- **Command:** `python -m experiments.token_split runs/`; `python -m experiments.cli_overhead`
- **Disproved if:** page plus history is under half of the total.
- **Task:** Baseline (split); AI calls (overhead).

### E2. Similar jobs: learned once, then nearly free
- **Claim:** similar runs use at least 95% fewer tokens than the first run, and succeed at least as often as the baseline.
- **Jobs:** 5 companies on Greenhouse, one job each.
- **Runs:** 3 rounds. Each round starts from an empty cache and visits the 5 companies in turn, starting from a different company each time: 3 first runs and 12 similar runs. Baseline: 3 runs per job, 15 in all.
- **Command:** `python -m hireloop run <url> --cache cache-e2-r1` for each job of round 1, then `r2`, `r3`; `python -m hireloop baseline <url>`; `python -m hireloop report runs/`
- **Report:** saving against the first run AND against the baseline; tokens of each similar run, not only the average; how many similar runs used zero; which questions needed AI; essay tokens separately and in the total; success, wrong answers, time.
- **Disproved if:** the average similar run is above 5% of the average first run, or its success rate is below the baseline's.
- **Known danger:** one small AI call is about 800 tokens or more, so a lean first run of a few thousand tokens makes one call on a similar run enough to miss 95%. If that happens it is reported so. The first run is never padded.
- **Task:** Repeat jobs; Baseline.

### E3. Same input, same path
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

### E5. Do-not-reuse guard, on and off
- **Claim:** refusing to reuse an answer when country, time, polarity or sponsorship differ removes wrong legal answers at a small cost in unknowns.
- **Runs:** the E4 held-out set, once with the guard and once without, for every source of a meaning: rules, saved wording, AI. The AI's replies are recorded once and scored both ways, so the guard is the only difference.
- **Report:** wrong with and without; correct matches the guard refused; extra AI tokens those refusals would cost.
- **Command:** `python -m experiments.meaning_eval FILE --guard both`, with `--saved KNOWN` for saved wording and `--proposals REPLIES` for recorded AI replies. The switch exists only in this offline script, never in the agent.
- **On recorded AI replies:** `python -m experiments.guard_replay` replays the logged full-call replies on tuning questions, without a new call. It judges the reading (all five parts) and the answer the test profile would give from it.
- **Disproved if:** wrong answers are equal with and without it. Then the guard is reported as not having earned its place on this data.
- **Result so far:** disproved on the 111 recorded replies. The guard stays in the code as a second net for legal questions, because a refused right answer costs one question and a wrong one is a false statement. The report says both.
- **One sealed test, once, at the freeze:** the AI reads QA's 100 tricky work-status wordings, which no builder has seen, with the agent's own prompt. The same replies are scored without protection, with the guard, and with the rule that an AI reading of a work-status question is never used. Its tokens stand on their own line. Fixed beforehand: that rule may be relaxed only with 0 wrong answers of 100, which supports "about 4% or less", not zero. Prompt, guard and rule are not changed afterwards.
- **Task:** Questions.

### E6. Tried: record and replay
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
- **Claim:** a new wording or extra field costs AI for that part only, then nothing.
- **Runs:** three cases: a reworded known question, an extra field, an extra page. Each: before, with the change, again. 9 runs on a local copy. Any similar run in E2 that met something new is the live example.
- **Command:** `python -m hireloop run <local url> --cache cache-e8`
- **Report:** tokens before, during, after; the prompt, showing that only the new question was sent.
- **Disproved if:** the prompt holds a question already known, or the run after uses any tokens.
- **Note:** a rewording the rules understand costs 0 tokens at once. That is a result too, but does not show learning, so one case must use a wording the rules do not know.
- **Task:** Any form; Broken forms (local copy).

### E9. A broken form repairs itself
- **Claim:** a changed form is repaired at the broken step only, and the next run is free.
- **Runs:** rename a field, move a field, new control type, extra page. Each: before, broken, after. 12 runs on a local copy of a real form. Plus one change picked by QA that the engineer has not seen, and one legal question reworded into a different one, which must be understood again and not repaired.
- **Command:** as E8, with the change switched on in the local copy.
- **Report:** tokens for each run, what was repaired and by which method, tokens against a full first run of the same form.
- **Disproved if:** a repair costs as much as the first run, the next run uses tokens, or the reworded legal question keeps its old answer.
- **Task:** Broken forms.

### E10. Best path by record, not chance
- **Claim:** the agent keeps the cheapest method that has proved reliable.
- **Runs:** training on the local form copy: the bandit of `systemdesign.md` §11, always the first method, and taking turns; 30 attempts, then 30 after a change that breaks one method, 10 seeds, the same attempts in the same order, both orders of the methods. Scripted: a cheap unreliable method against a dearer reliable one. Real: method scores computed from all raw logs. A simulation is labelled as one and never merged with browser attempts.
- **Command:** `python -m experiments.path_choice runs/`; the scripted case is a test in `tests/`.
- **Report:** successes, attempts, lower bound, tokens and time per method; each promotion and its reason. For each training policy, mean and range of failed attempts, tokens, time, attempts until a method is proven, and attempts to recover after the change. If the bandit does not win, that is the result. The scripted case is labelled as scripted. If the real data never changes a choice, that is stated.
- **Task:** Best path.

### E11. More kinds of site
- **Claim:** the same code transfers on Lever and Ashby.
- **Runs:** for each, the E2 plan: 5 companies, 3 rounds, 3 first and 12 similar runs. Baseline: 1 run per job, 5 for each site type, stated as thinner than E2. Workday: 2 companies up to the account step; the later pages and the extra page on a local copy only.
- **Command:** as E2, with `cache-lever-r1` and so on.
- **Report:** one table per site type, never one merged average; site-specific code listed.
- **Task:** Lever and Ashby; Workday.

### E12. Unseen links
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

### E14. Ask once (our own idea)
- **Idea:** the agent first fills everything it can, collects every question only the person can answer, asks them all together, and goes on in the same run. Asking a person is not new. What is measured is how much of a form it rescues, and at what price.
- **Claim:** more similar jobs are completed with the one round of questions than without it, with no extra AI tokens and no more wrong answers.
- **Runs:** none extra: the similar runs of parts A and F, which use `--assist`. Each run is compared with itself: its state just before the first question round against its end. No second run is needed, so nothing else can differ.
- **Report, for each job:** required questions open before the round; answers the person gave; rounds (a second one only for questions that appeared because of an answer); AI tokens before and after the round; seconds the person needed; outcome before and after; wrong answers, the agent's and the person's apart.
- **Disproved if:** fewer than half of the jobs that were not complete before the round are complete after it; or the round costs AI tokens; or it leads to a wrong answer by the agent.
- **Cannot show:** how long a real applicant needs, or whether they would answer truthfully. The person is a tester with prepared answers.
- **Task:** Assist.

### E15. Pairs: the second application on the same site
- **Claim:** the second application on a site uses at least 95% fewer tokens than the first.
- **Two meanings of "the same site", never mixed:** **S1**, another job at the same company. **S2**, another company on the same system. S1 is easier: most questions return word for word. S2 is the transfer the brief asks for.
- **Runs:** first job with an empty cache, then a second, different job with what the first one left; both runs go to the end without asking anyone; what stays open is listed. S1: at least 8 companies, on at least 4 systems. S2: at least 6 systems with two companies each, one of them a company's own page if one can be found. The systems aimed at are Greenhouse, Lever, Ashby, Workable, Teamtailor, SmartRecruiters and Personio; one that cannot be tested is named with the reason.
- **Choice of jobs:** by QA, by a rule fixed beforehand. Both jobs of a pair are chosen before the first is run, and the second is not chosen for being like the first.
- **Report, one line per pair:** tokens of the first run, tokens of the second, saving; AI calls and what each one was for; completed alone, or what stayed open, in each run; seconds; wrong answers. S1 and S2 have their own tables and their own averages. A saving is given only for pairs in which both runs were completed; the other pairs are listed with the reason.
- **The first run is allowed to cost.** It learns the whole form, optional questions and all options included, because that is what the second run lives on. So that nobody has to trust this, each first-run call is listed with what was saved from it. A call after which nothing new was saved counts as waste and is reported as such. The saving is also given against the baseline on the same job, which does not depend on how large our first run is.
- **Zero tokens is not the whole story:** the number of questions left open stands beside every saving. If a pair is run with `--assist`, the person's answers are counted, those used again apart from new ones, and it stands in a table of its own.
- **Rules on and off:** 3 S1 pairs and 3 S2 pairs are run a second time with the hand-written wording rules switched off (`--no-rules`, a switch for experiments only; checks for safety stay on). This shows what the agent learned and what we wrote.
- **What the second run may do:** new required questions that are harmless go to the AI together, in one short call, and are saved. Legal, consent and demographic questions never do. Nothing new means no call. A second call in one run is a defect. Every pair is also run with `--no-ai`, where such questions stay open. Both figures are always shown side by side, never one in place of the other.
- **Disproved for S1 if:** the average second run, its calls included, saves less than 95% against its own first run, over the pairs in which both were completed; or a saved reading leads to a wrong answer. S2 is judged in the same way and separately.
- **This rule was changed before any counted run existed.** It first said "more than 1 in 5 second runs needs an AI call". That fitted a design in which a person answered everything new. Now the AI reads what is new, so the tokens themselves are judged. An estimate made beforehand from public question lists expects 90 to 95% with the call, and a call in about 8 of 20 second runs.
- **Cannot show:** how a site behaves weeks later, or a third and tenth application.
- **Task:** Learning; Repeat jobs.

## 4. Metrics table

Filled by `report` from parts A, B and C only: one table for runs completed alone, one for runs completed with help. Every run counts in the success rate; runs that were not completed stand in a list below. Other site types get their own copy.

| Metric, completed runs | AI every time (15 runs, 5 jobs) | First run (3) | Similar run (12) | Exact repeat (10) |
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
| Goal: 95% fewer tokens, stretch 99% | E15 (S1 and S2 apart), E2 | Learning; Repeat jobs |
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
| Proof: one idea of our own | E14; E5 is the idea that did not work | Assist; Questions |
| Metrics table | §4 | Submission |
| Submission: document, repo link, 5 to 10 minute video, uncut recording, logs, failure log | file checklist | Submission |
| Submission: deadline and message to the organiser | done by the operator | operator |
| Scoring weights | order of work: E2, E12, then E9, E4 | supervisor |
| Referral bonus | nothing to prove | none |
