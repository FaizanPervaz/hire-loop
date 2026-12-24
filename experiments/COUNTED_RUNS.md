# Running one pair

All runs of a pair are made from one commit. The person is invented; the sheets are written and
hashed before the first run (experiments.md 3).

## What a pair starts from

The list at the start, filled once in the app and saved (`profile.json`), the CV, and its lines, made once per CV before
any pair: `python -m experiments.cv_lines DIR0 --cv CV.pdf --profile P.json`. It prints the tokens and the sha256 of
`cv.lines.json`; the hash goes into the plan with the other seals. The same file goes into every pair, for both agents.
No pair pays for it; the sum does. No answer is given for a single job, before or during it: `--answers` is not used.

## Steps

1. `python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --cv-lines DIR0/cv.lines.json --sheets S1.json S2.json`
2. `python -m hireloop app --test-person --home DIR/app`: apply to job 1, then job 2.
3. `python -m experiments.pair_folder DIR --repeat`
4. `python -m hireloop run URL2 --home DIR/repeat --no-ai`
5. For each job: `python -m hireloop baseline URL --home DIR/repeat`. Its `run_start` says what it was given
   (`given`); a run with `cv_lines` 0 is not used.
6. `python -m experiments.pair_row DIR/app --sheets DIR/sheets --repeat R.jsonl --baseline2 B2.jsonl`

The repeat and both baselines write into `DIR/repeat/runs`. Each command prints its run id: note it as you go. In a
log's `run_start`, `agent` says `learn` (the repeat) or `baseline`, and `url` says which job. A run that was not made
is left out of the command and reads "not planned" in the row.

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
Give the script `--testers V.json`: `{"RUN_ID": {"KEY|0": ["right", "right"]}}`, the place as the row's JSON names it
(`at`). Only two that agree change a verdict.
