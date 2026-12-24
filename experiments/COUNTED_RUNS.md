# Running one pair

All runs of a pair are made from one commit. The person is invented; the sheets are written and
hashed before the first run (experiments.md 3).

## What a pair starts from

The list at the start, filled once in the app and saved (`profile.json`), the CV, and its lines, made once per CV before
any pair: `python -m experiments.cv_lines DIR0 --cv CV.pdf --profile P.json`. It prints the tokens and the sha256 of
`cv.lines.json`; the hash goes into the plan with the other seals. The same file goes into every pair, for both agents.
No pair pays for it; the sum does. No answer is given for a single job, before or during it: `--answers` is not used.

## The sheet

A question that may stay empty or hold a value lists both: `"check": "one_of", "expected": ["https://...", ""]`.

## Steps

1. `python -m experiments.pair_folder DIR --profile P.json --cv CV.pdf --cv-lines DIR0/cv.lines.json --sheets S1.json S2.json`
2. `python -m hireloop app --test-person --home DIR/app`: apply to job 1, then job 2.
3. `python -m experiments.pair_folder DIR --repeat`
4. `python -m hireloop run URL2 --home DIR/repeat --no-ai`
5. For each job: `python -m hireloop baseline URL --home DIR/repeat`. Its `run_start` says what it was given
   (`given`); a run with `cv_lines` 0 is not used.
6. `python -m experiments.pair_row DIR/app --repeat ... --baseline1 ... --baseline2 ... --sheets DIR/sheets`

The repeat and both baselines write into `DIR/repeat/runs`. Each command prints its run id: note it as you go. In a
log's `run_start`, `agent` says `learn` (the repeat) or `baseline`, and `url` says which job.

A baseline that was given answers and finishes reads "completed with the answers given".
