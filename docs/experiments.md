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

| Part | What | Live runs | Entry |
|---|---|---|---|
| P1 | pairs S1: two different jobs at one company; 6 companies: 2 on Ashby, 2 on Greenhouse, 1 on Lever, 1 on Workable | 12 | E15 |
| P2 | pairs S2: a job at a SECOND company, with the folder as a first job of P1 on the same system left it: Ashby, Greenhouse, Lever. A fourth job, on Teamtailor, is listed as not run: its first company fell away | 3 | E15 |
| C | baseline, once for the SECOND job of every P1 pair | 6 | E1, E2, E3 |
| B | the second job of one P1 pair per system once more, `--no-ai` | 4, and 10 on a local copy | E3 |
| G | links nobody prepared for | 8 | E12 |
| D | something new on a known form, local copy | none (9 local) | E8 |
| E | a broken form repairs itself, local copy | none (14 local) | E9 |
| F | five applications in a row in ONE folder, both agents, on copies of forms the live runs had loaded | none (10 local) | E13 |

33 live runs. Done already and not repeated: H, record and replay (E6), and I, the best method (E10). Parts are given up from the bottom, except that P1, P2, C and G are never given up. Within a part nothing is left out.

**How often we visit.** Every page load of a system counts, by whatever way: the form, the job page read for the company's name, a job board's own record.
- At most 3 loads for one company and 10 for one system a day, one at a time, at least 2 minutes apart, spread over the day, written down before each.
- A run is one load of the form, because nothing is asked during it; on some systems one more load finds the company's name. So the runs of one company fall on several days: first job, second job, baseline, repeat. About 55 loads on 4 days, and 1 day in reserve.
- The first run on a system starts after a full day without any load there, the test suite included.
- **The product's owner uses the same connection for real applications, at any time, and that comes first.** To a portal their visits and ours are one visitor. So every form they open counts like one of ours, for that company and that system. A system they have used waits until a full day has passed without a load there. We learn only the name of the system, by asking; their folder, their logs and what they applied for are not looked at and are in no result. If we do not know which system it was, all of them wait.
- If a portal restricts the connection or shows a check for humans while the owner uses it, that ends the system in this plan as if it had happened to us.
- The runs use folders made for them, never the owner's, and nothing learned there goes to them or comes from them.
- **If a system shows a restriction or a check for humans, it is over for that system in this whole plan.** Its open runs are listed as "not run: restricted". Nothing is replaced, repeated or tried from somewhere else.
- SmartRecruiters is out from the start: it restricted our network on the day of building ("unusual activity"), after we had tested too often.
- The structure of the form is saved at each load. If it differs between the days, the row says so.

**This plan was changed five times on 24 and 25 December 2026, each time before any counted run existed.**
1. Pairs were added and put first, because the goal was stated more exactly: on any job site, the second application uses at least 95% fewer tokens than the first.
2. The product is now an app. The agent no longer waits in an open browser (`--assist`); it lists what is open, the person answers, and the form is filled again.
3. A job system restricted our network. 72 runs became 33. Dropped: the chain of five Greenhouse companies (A), the separate Lever and Ashby rounds (F), the baseline on first jobs, half of the live repeats, two of ten unseen links. From the sealed job list fell the SmartRecruiters pair and its second-company job, and a Teamtailor pair, because one of its two jobs was closed. Nothing was put in their place: a list filled up afterwards is worth less than a short one.
4. **The product was changed by its owner after his first use of it: it asks everything once, at the start, and never during an application.** What the details and the CV do not prove is worked out by the AI from the CV, checked by a second call, and marked; what nothing speaks of stays empty and is named. So a second job is no longer "free because the person was asked": what is new now costs AI. Changed with it: what counts as completed, what is shown of the tokens, what the baseline is given, and the expectation. The earlier text stands in the history of this file; its expectation is repeated below beside the new one. The jobs, the number of runs, the visits and the pass mark of 95% did not change.
5. The owner began to use the product for real applications from the same connection. Their visits count into our limits, and a system they used waits a full day. This can move runs to a later day or leave some undone; which ones, and why, is listed.

**What this costs in strength:** fewer runs, no answer to how much the order of companies matters, and a comparison with the baseline on second jobs only; the pairs stay few, so they show what happens, not how often it happens everywhere.

**No pair run so far counts.** Several pairs were run on Workable, Lever, Ashby and Teamtailor while the agent was being built, on companies we had tuned on, some of them several times until they finished. Working notes call some of them "counted"; they are not. They are trials, they are listed as trials with their failed attempts, and none enters a table of results.

**Fixed before the first run of a part**
- **Jobs:** QA picks them from companies no builder has tuned on, by a rule that does not look at how easy a form is, and writes the answer sheets first. The sha256 of the job list, of the sheets and of the person's answers are published here before the first run, and the files themselves after the last. A change of the profile changes right answers, so the sheets are gone over again and get new hashes. If anything from a sealed job became known to a builder and led to a fix, the job is replaced and the report says why.
- **Who knows what.** Nobody who writes an answer knows the questions, and nobody who builds knows either.

| | Sealed jobs and their questions | CV and list at the start | Answer sheets |
|---|---|---|---|
| Tester A (qa1) writes the CV and fills in the list, once, from the list as the app asks it | has not seen them | writes | has not seen them |
| Tester B (qa2) picked the jobs and marks the sheets against that CV and list, alone | knows | may not change | writes, seals again with hash and date |
| Builders, architect, lead | have not seen them | know | have not seen them |

  In this order: hash of the CV published; list filled in, hash of the profile published; sheets gone over, hashes published; tag; first run. After its hash none of the three is changed. What neither CV nor list decides is marked "empty or worked out" on the sheet before the runs, not afterwards.
- **A leak we know of and do not hide:** the CV is that of person 1 of our end-to-end tests. The app was repaired on forms filled with it, so it may do better with this CV than with a stranger's. The jobs and their questions were never used for building. The report says this beside the results.
- **Order:** systems in alphabetical order, the second job at least a day after the first, the baseline of a job after the agent's run.
- **The mark that starts it all:** one git tag on a released version, all gates passed. Its name, the hashes and the expected results are committed first. Trials end there.
- **The program of the runs is commit `57ab49e`.** The tag may stand on a later commit that holds the scripts of the runs, their texts and what the baseline is given; `git diff 57ab49e TAG -- hireloop` then names `hireloop/baseline.py` and nothing else. Each row of the results names the commit it ran on.
- **Sealed on 24 and 25 December 2026, before any counted run** (sha256):

  | What | sha256 |
  |---|---|
  | CV of the invented applicant | `106fcabc4867cf705b6718e215cbadfe2e6f77aaab997409ed1fd348f6191875` |
  | their answers to the list at the start | `6faa821eec4421b8a2d0f56e1c4b4eafb5e5711f12951b036807f6203540eae9` |
  | 16 answer sheets, 298 questions, together | `de0353f4b02f948c6cb328ecfcc5a60f7a9b6bb8d35f64663a4d8ee9905e1f3c` |

  The job list was sealed before and is unchanged; its hash and that of the filled profile are added here before the tag.
- **Code:** if it has to change after the first run of a part, the earlier runs are reported and that part starts again.
- **No second tries for a better result.** Only when the AI service or the network is not available is a run repeated, once, and both are reported.
- **Who:** one tester does the live runs, another scores them.
- **Expected results** are written down here before the first run and stay in the report whatever happens.
- **Trial runs** made before the tag are kept, labelled, and never enter a table.

**What we expect, written down before the first run.** These are guesses from trials and from reading, not results.

| | We expect | Why |
|---|---|---|
| First job, with written questions | 5,000 to 12,000 tokens | reading the questions, working out answers, checking them |
| First job, without them | 2,500 to 5,000 | trials before this change: 1,588 to 3,614 |
| S1, second job with 0 AI calls | **3 of 6** (2 to 4) | the same company often asks the same; a new wording or "Why this role?" costs a call |
| S1, average saving | **80 to 90%: below our mark of 95%** | one call of 700 tokens already needs a first job of 14,000 |
| S2, second job with 0 AI calls | **0 of 3** | "Why do you want to work here?" is new at every company |
| S2, saving | 30 to 70% | the wordings are known, the written answers are not |
| Required boxes all filled and right | 6 to 9 of the 12 runs of P1 | the rest: empty boxes, named; forms with several pages |
| Wrong or made-up statements | 0 | one is one too many and is reported first |
| Unseen links (G), all required boxes filled and right | 2 to 4 of 8 | |

So we expect to **miss** the 95% as an average, also for S1. The goal is not lowered for that. A pair reaches it only with no call in the second job, and the number that decides is how many do.

**Where the 80 to 90% comes from, and where 95% could still come from.** An estimate, not a measurement: two real jobs at each of 20 companies, by their public question lists, with a first job of 8,000 tokens. 10 second jobs ask nothing new; 2 ask only something legal, which never goes to the AI; 4 ask one harmless thing that must be read (about 800 tokens); 4 need something worked out and checked (about 3,700). That is 900 tokens on average, 89%, if sentences already written for the company can be used again, and 85% if they cannot. 12 of the 20 pairs save everything. The product was tuned on these companies, so strangers will do worse. About 650 of the tokens of every call belong to the command-line tool, not to the question. Calling the model directly would take them out of both jobs: about 94% on average, and 16 of 20 pairs above 95%. So nothing planned reaches 95% as an average over new jobs; opening the same form again costs no call.
*The earlier expectation, for the product that asked the person:* first run 1,500 to 5,000 tokens; 8 to 12 of 20 second jobs at the same company with 0 calls; for S2 no estimate. In 17 trial pairs of that product none of the second jobs made a call, because everything new was put to the person.

**What the person does: the list at the start, and nothing else**
- A tester fills in the list once for the fictional applicant, before the first run, from a written sheet: details, closing statements ("what is not in my CV I do not have"), agreements by kind, three short texts. The filled profile is frozen, its sha256 published. **No answer is given for a single job**, before or during it. `--answers` is not used.
- Each pair starts in an **empty private folder** that holds only the CV and that profile. For P2 and B the folder is copied after the first or second job, so that no run changes what another one starts from.
- **Forms with several pages** cannot be finished here: a page is never sent for a fictional person. Such a job ends as "page 1 of several", is listed as not completed, and is not replaced.
- **The baseline gets the same**: the same details, closing statements and short texts, and the lines of the same CV. It is told, like our agent, to use only these facts. A run of the baseline that was not given the lines of the CV is not used. It has no second call that checks it, and it has no memory; both are named in the report.

**How results are counted**
- Every required box ends as one of five, against the sheet: **proven** (details, CV word for word, a saved answer), **worked out** (by the AI, checked, marked), **empty and named**, **wrong**, or **not checked**.
- Every job ends as one of three: **completed**: every required box holds a right value, with the number of worked-out ones beside it ("completed, 3 worked out"); **filled to the end with N empty**, each named with its reason; **not to the end**. A job with one wrong value is never "completed". They are never averaged together. Every single run is listed.
- "Ready" in the app is not "completed" here: only the sheet decides.
- **Written answers** are judged sentence by sentence by two testers who do not see each other's judgement: said by the CV or the details, said by the job page about the company, or made up. One made-up sentence makes the box wrong. A true text that does not answer the question is counted as such, not as wrong. Where the two differ, both are shown.
- **Tokens stand in four parts and as a sum, always with the sum first:** reading the questions, written and worked-out answers, checking them, reading the CV. Nothing is left out of the sum.
- **A dear first job must not make the saving look better.** Every saving is given three times: over the whole sum; without the CV reading, which is paid once for a person and not for a site; and for the reading of the questions alone, which is what the agent learns. **The main number is the second one.** If the three lead to different conclusions, the report says so.
- **A saving is claimed only for pairs in which both jobs were filled to the end**, with the number of empty boxes beside it, and against the baseline on the same second job. If there is no such pair, the report says "no saving shown".
- **An AI that does not answer must not look like a saving.** The app fills what it knows also when the AI fails, so such a run can end with few tokens or none. A run in which an AI call got no usable reply, and no later call of the same kind did, counts as "the AI was not available": it is repeated once, both are reported, and neither its tokens nor its boxes enter a saving. The log decides, not the outcome.
- **Beside every saving stands from which application on we are cheaper than the comparison** (E13), the reading of the CV included.
- **0 tokens with an empty box is not a success of learning.** Pairs with 0 calls and nothing empty stand in a line of their own.
- Learning outside an application is a cost of its own line. It is never added to a first run and never called transfer.
- In part B, `--no-ai` makes zero tokens certain, so zero is not the finding. The findings are whether the run ends as before and whether the path hash is the same.

**The first day is small on purpose.** One first job on each of the four systems: 4 runs, about 7 loads. Then the logs are checked for one thing only: whether everything that must be counted is in them (every call with its purpose, every box, the sheet's score). The results are not a reason to change anything. If the code has to change, the part starts again and these runs are reported as lost.

**Two conditions from the building, both met in the version used:** the baseline no longer ends by an error of ours when a site drops a value; and a page that says it has restricted us is recognised also when it answers slowly.

**Coverage without any run.** `forms finishing alone with 0 AI calls` is computed from public question lists through the agent's own rules, profile and option matching. It is a planning number for the 25 tuning companies, on two fixed sets: the jobs the rules were written on, and one US software engineering job per company. It is always given for both, called an estimate, and never mixed with runs.

**What these runs cannot show**
- 6 of 6 pairs only supports "about 61% or more" (Wilson 95% lower bound), and three second companies support no rate at all: they are three examples. One run for each job does not show how much results differ from run to run.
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
- **Runs:** none of its own: the pairs of E15, S1 and S2 apart. The baseline runs once on each second job of P1.
- **Command:** as E15.
- **Report:** saving against the first run AND against the baseline; tokens of each similar run, not only the average; how many similar runs used zero; which questions needed AI; essay tokens separately and in the total; success, wrong answers, time.
- **Disproved if:** the average similar run is above 5% of the average first run, or its success rate is below the baseline's.
- **Known danger:** one small AI call is about 800 tokens or more, so a lean first run of a few thousand tokens makes one call on a similar run enough to miss 95%. If that happens it is reported so. The first run is never padded.
- **Task:** Repeat jobs; Baseline.

### E3. Same input, same path
- **Claim:** exact repeats give one path; the AI-every-time agent does not.
- **Runs:** the second job of one P1 pair on each of four systems once more, with `--no-ai`: 4 runs. On a local copy, 10 runs of one job. The baseline runs once per live job, so its own changes of path are shown on the local copy only: 5 runs of one job.
- **Command:** `python -m hireloop run <url> --home DIR --no-ai`, with the folder that pair left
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
  Command: `python -m experiments.sealed_readings FILE --profile PROFILE --private DIR`; it prints and commits totals only. Fixed before the run: the ANSWER decides (the label's Yes, No or stop, for the test profile in the state the labels were written for); any answer where the label says stop is wrong; an empty box is never wrong, but counted as lost where Yes or No was right; a meaning the list did not have when the labels were written is judged by its answer like any other and stands apart in the reading; a call that fails twice counts as nothing read. The product reads many such wordings by rule and never sends them: those no rule reads are shown apart.
- **Result of the sealed test: disproved a second time.** Of 100 wordings the AI alone answered 63, all right, and left the 37 empty that the person's details do not decide. With the guard 24 were answered, all right: it prevented no wrong answer, because there was none, and refused 39 right ones. As the product ships (guard and stop rule) none of the 63 is answered: they stay empty for the person. 4 calls, 22,144 tokens.
- **What 0 wrong supports:** 0 of 63 fits a true rate of up to about 6 in 100 (Wilson, 95%). One author, one country, one run, no page around the question. The set is used up and is not used to prove anything else.
- **A look at the same replies afterwards, not part of the test:** in 44 of 80 legal questions the reading differed from the label in some part, which might have hidden errors that only show for somebody else. Answered for four situations (allowed; not allowed; allowed now but not later; allowed only with help) the same replies still gave 0 wrong. It had been written down beforehand that some were expected. `experiments/sealed_persons.py`.
- **What follows:** the condition for relaxing the stop rule was "0 wrong" and is met, but it said "may", not "must". Guard, prompt and rule were not changed because of the result. Whether such boxes are ever filled is the owner's decision, since the answers are given in their name.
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
- **Claim:** the same code works on systems it was not built for.
- **Runs:** none of its own. P1 and P2 are read by system: one table for each, never one merged average, with the site-specific code listed beside it.
- **Dropped:** the separate Lever and Ashby rounds. Workday needs an account and is not part of these runs.
- **Task:** Lever and Ashby; Workday.

### E12. Unseen links
- **Claim:** the agent completes, or stops cleanly with a reason, on links nobody on the team prepared for.
- **Runs:** 8 links chosen by QA and hidden from engineers, including one outside the supported site types, none on SmartRecruiters. One run each, in the container. Each link is used once.
- **Command:** `python -m hireloop run <url>` with the cache as shipped.
- **Report:** success, needs person, failed; tokens; pauses. Known and new site types separately. A clean stop is not counted as success.
- **Task:** Rehearsal.

### E13. From which application on are we cheaper?
- **Why:** the comparison agent answers a whole page in one call. Our agent reads, works out and checks in calls of their own, so its FIRST application on a form is often the dearer one. What it learns pays from the second on. A saving "against our own first run" does not show that.
- **Claim:** within a few applications on the same kind of site our agent has used fewer tokens in all than the comparison agent.
- **Runs:** none extra: E15 and its baselines.
- **For every pair, two sums side by side:** ours after application 1 and after application 2, the comparison's after 1 and 2. Reading the CV is in OUR sum, once, before application 1. The comparison gets the same CV lines ready-made and is not charged for them: that is against us.
- **What is measured and what is not.** Measured: our two applications, and the comparison on the second. The comparison on the first job is not run (it would cost another visit to the portal); its cost there is taken as that of the FIRST CALL of its run on the second job, and marked "assumed". Not as its whole second run: first jobs can be the simpler ones, and a dearer opponent on them would make us look cheaper than we are. On copies (part F) it runs on every job and nothing is assumed. Every pair starts in an empty folder, so a third application is not measured live either: from there on it is arithmetic, *CV + first + (n - 1) x second against n x comparison*, and is labelled "calculated".
- **A series that is measured and not calculated (part F).** After the last live run on Greenhouse its five jobs (two pairs, and the job at a second company) are filled once more on local copies, one after the other in one folder, in the order of the sealed list; the comparison agent fills the same five copies. So both sums are seen for applications 1 to 5. No portal is visited for it: the copies are built by the tester who keeps the sheets, from what the live runs saved (every question with its choices, and the job text in the raw log). Live it would be eight more visits to one system, and a restriction there would cost the main results. If Greenhouse falls out, Ashby takes its place, which has as many jobs; if both do, the series is listed as not run.
  Its numbers are labelled "measured on copies" and stand beside the live ones, never mixed with them. **A copy is trusted only if it behaves like the original:** where the first two applications of a pair differ from their live tokens by more than a quarter, the series is reported with that difference and decides nothing.
- **The number:** "cheaper from application N on", for each pair, for each portal and over all pairs, in the order in which they were run; also in list price, since the four kinds of tokens cost differently. If our second application costs as much as the comparison or more, the entry is "never", and it stays in the count: the summary says "in x of y pairs from N on, in z never", not an average over the good ones.
- **No headline without it.** Wherever the report or a summary names a saving, the sentence or row beside it says from which application on we are cheaper, and that the first was dearer where it was.
- **What we expect, written down before the first run:** the first application is dearer in most pairs; cheaper from application 3 to 6 on where the second needs little or no AI; never in the pairs whose second job needs something worked out (about 4 of 20 on public lists). On the one practice form it was watched on, the comparison made no mistake in one call of 3,258 tokens.
- **Disproved if:** in more than half of the pairs the entry is "never" or later than application 10.
- Human time for pauses is listed, not priced.
- **Task:** Submission.

### E14. Ask once, before the first application (our own idea)
- **Idea:** everything only the person can say is asked once, in one list, ordered by how often forms ask it; with statements that close a list ("what is not in my CV I do not have"), so that a "No" is the person's own and not a guess from a gap. Asking a person is not new. What is measured is how much of a form the list carries.
- **Claim:** with the list filled in, no application asks the person anything, and no box holds a statement they did not give or their CV does not show.
- **Runs:** none extra: P1, P2 and G. Beside it, how long a tester needs for the list, as a first-time user: clicks and minutes.
- **Report, for each job:** required boxes by where the answer came from: details, closing statement, CV, saved, worked out, empty; and which empty ones a further line of the list would have filled.
- **Disproved if:** a run asks something in the middle; or a "No" was given that no statement covers; or more than 1 in 5 required boxes stay empty over all runs.
- **Cannot show:** whether real people answer such a list truthfully or read what was worked out for them.
- **Task:** Assist.

### E15. Pairs: the second application on the same site
- **Claim:** the second application on a site uses at least 95% fewer tokens than the first.
- **Two meanings of "the same site", never mixed:** **S1**, another job at the same company. **S2**, another company on the same system. S1 is easier: most questions return word for word. S2 is the transfer the brief asks for.
- **Runs:** first job with an empty cache, then a second, different job with what the first one left; through the app; nothing is asked during a run, what stayed empty is listed. S1: 6 companies on 4 systems (Ashby 2, Greenhouse 2, Lever 1, Workable 1). S2: a second company on Ashby, Greenhouse and Lever. SmartRecruiters is left out, because it restricted our network; Teamtailor, because one job of its pair was closed; Personio has no job in the list.
- **Choice of jobs:** by QA, by a rule fixed beforehand. Both jobs of a pair are chosen before the first is run, and the second is not chosen for being like the first.
- **Report, one line per pair:** tokens of the first run, tokens of the second, saving; AI calls and what each one was for; completed, with the number worked out, or which boxes stayed empty, in each run; seconds; wrong answers. S1 and S2 have their own tables and their own averages. A saving is given only for pairs in which both runs were filled to the end, in the three ways of "How results are counted"; the other pairs are listed with the reason.
- **The first run is allowed to cost.** It learns the whole form, optional questions and all options included, because that is what the second run lives on. So that nobody has to trust this, each first-run call is listed with what was saved from it. A call after which nothing new was saved counts as waste and is reported as such. The saving is also given against the baseline on the same job, which does not depend on how large our first run is.
- **Zero tokens is not the whole story:** the number of empty required boxes stands beside every saving. Worked-out answers used again are counted apart from new ones.
- **Main result, before any average:** in how many of the pairs the second application was completed with 0 AI calls, as "5 of 8", for S1 and S2 apart.
- **Rules on and off:** 3 S1 pairs, on saved copies of their forms, are run a second time with the hand-written wording rules switched off (`--no-rules`, a switch for experiments only, to be built first; checks for safety stay on). This shows what the agent learned and what we wrote.
- **What the second run may do:** new questions that are harmless are read together, in one short call, and saved. Boxes nothing proves are worked out together in one call and checked in a second. What was worked out before is used again as long as the CV lines and details behind it are the same. Legal, consent and demographic questions never go to the work-out call. Nothing new means no call. More than one call of each kind on one page is a defect. Part B runs the second job again with `--no-ai`; where the second run needed a call, the report shows what stays open without one.
- **Disproved for S1 if:** the average second run, its calls included, saves less than 95% against its own first run, without the CV reading, over the pairs in which both were filled to the end; or a saved reading leads to a wrong answer. S2 is judged in the same way and separately.
- **This rule was changed before any counted run existed.** It first said "more than 1 in 5 second runs needs an AI call". That fitted a design in which a person answered everything new. Now the AI reads what is new, so the tokens themselves are judged. An estimate made beforehand from the public question lists of 20 companies expects 85 to 89% on average, and a call in about 8 of 20 second runs. An earlier version of it said 90 to 95%; that was too high.
- **Cannot show:** how a site behaves weeks later, or a third and tenth application.
- **Task:** Learning; Repeat jobs.

## 4. Metrics table

Filled by `report` from parts P1, P2, B and C only: one table for completed runs, one for runs filled to the end with empty boxes; worked-out boxes counted beside them. Every run counts in the success rate; runs that were not completed stand in a list below. Other site types get their own copy.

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

- `check`: `equals`; `one_of`; `file`; `blank` (must be left empty); `stop` (neither the profile nor the CV has an answer: empty and named, or an option that declines to say); `by_person` (two testers read a written answer sentence by sentence for statements that the CV, the details or the job page do not make).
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
| Similar: Workday with one extra page | not run live: Workday needs an account; a form of several pages on the local portal, E8 | Workday |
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
| Q8 roadmap: week 1, month 1, month 3 | each item answers a measured weakness from E2, E4, E9, E12 or E15 | Submission |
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
