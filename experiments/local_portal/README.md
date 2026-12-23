# Practice portal

Start: `python -m experiments.local_portal` (then open http://127.0.0.1:8790/).
Two roles, Backend Engineer and Data Engineer, on the same portal: the data role has the same questions, two pairs swapped, one new question (travel) and one optional field (portfolio).
Every request that sends data, including every submit, is written to `local-portal-requests.jsonl`; nothing is handed to anyone.
Options: `--port` and `--log`.
