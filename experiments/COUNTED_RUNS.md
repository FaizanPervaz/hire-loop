# Running one pair

The order and the limits in `docs/experiments.md` 3 win over this page.

All runs of a pair are made from one commit. The person is invented; the sheets are written and
hashed before the first run (experiments.md 3).

## What a pair starts from

The list at the start, filled once in the app and saved (`profile.json`), the CV, and its lines, made once per CV before
any pair: `python -m experiments.cv_lines DIR0 --cv CV.pdf --profile P.json`. It prints the tokens and the sha256 of
`cv.lines.json`; the hash goes into the plan with the other seals. The same file goes into every pair, for both agents.
No pair pays for it; the sum does.

The price of the CV, C, is two readings, both once and both in OUR sum: what `experiments.cv_lines` prints, plus what
the app spent when the tester uploaded the CV and it found the details (the log in `cv-runs/` of the folder in which
the list was filled).

No answer is given for a single job, before or during it: `--answers` is not used.

## Steps

`DIR`, `DIR0` and `LIST` lie outside any git folder, which the app refuses. Before every run that loads a page,
`python -m experiments.pair_folder DIR --check --links URL1 URL2 --cv-log DIR0/cv-runs --cv-log LIST/cv-runs` must say
`checked`: the CV and its lines in each folder, one invented profile, a sheet for each link, both CV logs, nothing
uncommitted. `DIR/repeat` is looked at once it is there, so run it again after step 3.

1. `python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --cv-lines DIR0/cv.lines.json --sheets S1.json S2.json`
2. `python -m hireloop app --test-person --home DIR/app`: apply to job 1; job 2 comes at least a day later, from the same folder. At least 2 minutes between two loads of a live page, and each load is written down before it is made.
3. For every pair: `python -m experiments.pair_folder DIR --repeat`. It makes `DIR/repeat`, which the comparison runs
   from.
4. Only for the one pair of each system that has a repeat run: `python -m hireloop run URL2 --home DIR/repeat --no-ai`
5. For job 2 only: `python -m hireloop baseline URL2 --home DIR/repeat`. Its `run_start` says what it was given
   (`given`); a run with `cv_lines` 0 is not used.
5b. ON LOCAL COPIES ONLY (dry pairs, part F), never on a live page: `python -m hireloop baseline URL1 --home
   DIR/repeat`, after step 5, from the same folder. Its log goes into step 6 as `--baseline1 B1.jsonl`. On live pairs it
   is left out: it would be one more visit; the row then assumes the first call of the run on job 2 and says so.
6. `python -m experiments.pair_row DIR/app --sheets DIR/sheets --repeat R.jsonl --baseline2 B2.jsonl --cv-log DIR0/cv-runs --cv-log LIST/cv-runs > rowN.txt`
   Both readings of the CV are named (with one missing, no break-even is counted): `LIST` is the folder in which the list was filled. Save each pair's row to a file
   of its own.
7. Break-even, after the last pair: `python -m experiments.pair_row --all row1.txt row2.txt ...` (running sums for each
   portal and in all).

The repeat and the comparison write into `DIR/repeat/runs`. Each command prints its run id: note it as you go. In a
log's `run_start`, `agent` says `learn` (the repeat) or `baseline`, and `url` says which job. A run that was not made
is left out of the command and reads "not planned" in the row.

Keep every run folder whole (`pages/`, `runs/`, `cv-runs/`) and delete nothing: the applications after the second are
measured later on copies made from them (experiments.md, part F).

One run on its own, such as a first job of the first day:
`python -m experiments.pair_row --one DIR/app/runs/RUN.jsonl --sheets DIR/sheets` (the CV read on upload is in
`cv-runs/` and is counted only in the pair's row).

## The sheet

`check` is one of `equals`, `one_of`, `file`, `blank`, `empty_or_declining`, `open`, `written`; any other word stops
the script. A box that may stay empty or hold a value says `"empty_is_right": true`. Values are compared as written
(case and spacing apart): list every spelling that is right.

## What the row says

The sheet decides, for both agents by the same rules; "ready" and "done" decide nothing.

- A box is `right`, `wrong`, `empty`, `open_true`, `testers` (not for a script to say) or `not_reached`.
- A job is `completed, N worked out`, `filled to the end, N empty, M to be judged`, `page 1 of several`,
  `not to the end`, or `not completed: wrong: …`.
- Filled to the end: `success.submit_reached`, no wall or restriction, not several pages, no crash, no step cap.
- A saving needs both jobs filled to the end, every token counted and no call left without a reply. It is given
  without the CV reading (the main one, which the 95 % goal reads), whole, and for reading the questions alone.

## The testers' verdicts

Boxes marked `testers` (written answers above all) are decided by two people who do not see each other's judgement.
A box of the sheet that was never on the page (`not_reached`, such as a follow-up that did not appear) is ruled on
the same way, under its label. Give the script `--testers V.json`: `{"RUN_ID": {"KEY|0": ["right", "right"]}}`, the place as the row's JSON names it
(`at`). Only two that agree change a verdict.
