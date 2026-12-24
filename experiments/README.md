# Experiments: which script made which number

Each script writes a new result file into `evidence/experiments/` with the commit and the hashes of its inputs.

| Script | What it shows | Start | Loads anything from outside |
|---|---|---|---|
| `bandit_compare.py` | how fast four rules find a way that works again after a field's id changed | `python -m experiments.bandit_compare` (about 10 minutes); `--scripted` for made-up ways | no |
| `record_replay.py` | what a recording of one job is worth on other forms | `python -m experiments.record_replay local` | `local`: no. `record`, `replay`: a real page, refused without `--live` |
| `second_job.py` | how many questions of a second job stood word for word on the first | `python -m experiments.second_job` | no |
| `reuse_count.py` | how many wordings repeat at another company | `python -m experiments.reuse_count` | no |

`bandit_compare.py` is byte for byte the file that made its result: the result file holds its sha256. `record_replay.py` made its result at the commit named there; since then only the explanation on top and `--live` were added. Both use the agent itself, so running them on a later version of the agent can give other numbers.
