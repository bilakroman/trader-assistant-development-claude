# Decision log: lead
| Time (CET, 2026-12-12) | Decision | Reason |
| --- | --- | --- |
| 14:16 | started load collector LOAD_TAG=i8, load and usage monitors | D-095 item 4 |
| 14:2x | asked the owner for the log directory and the work secrets directory; stopped until the log directory was agreed | design-i8 planning duty 0 |
| 14:3x | logs: own directory per agent under `reports/i8/`, in the main copy, committed by the lead | owner |
| 14:4x | work secrets `secrets/work/`; `/secrets/` added to `.git/info/exclude` | owner; records/i8 has no ignore rule yet |
| 14:4x | catalogue rows as `gate` rows first; briefs with set tests turn them into set rows | self-check needs tests for set rows |
| 14:5x | briefs: Sonnet only, web code and web checks by different agents, secrets root = main copy | owner; D-053; design-i8 "Secrets" |
| 15:xx | verifier T-I8-06-V on Haiku as a trial, own brief with success lines; others stay on Sonnet | owner; weak control is the risk |
