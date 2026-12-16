# Iteration 9 resources (lead, 2026-12-16)

## Host (collector files load-2026-12-{14,15,16}-i9.csv)
| Day | Samples (UTC) | load1 max / mean | above 5: total / in a row | above 7: total / in a row | MemAvailable min |
| --- | --- | --- | --- | --- | --- |
| 12-14 | 2298, 11:57-21:31 | 15.88 / 1.75 | 1920 s / 435 s | 765 s / 285 s | 2811 MiB |
| 12-15 | 1737, 09:04-20:15 | 9.91 / 1.26 | 600 s / 165 s | 120 s / 75 s | 2995 MiB |
| 12-16 | until 12:21 | 6.78 / 1.93 | 120 s / 45 s | 0 / 0 | 3582 MiB |
Within D-082 (above 5 at most 10 min in a row, above 7 at most 5 min); swap at most 20 MiB. Disk free at the end: 9.5 GB.

## Heavy runs
Dev acceptance: market-data 17 min, strategy-execution 20 min, gateway 7 min, web 19 min (1905d83); strategy-execution
21 min (403402e), 20 min (ac24050). Repeated runs during the tasks: findings 9, 11.

## Agents
Workers and verifiers on Sonnet 5.5, no Opus; lead on Sonnet 5.5, 4 sessions. Peak context / output, thousands of
tokens (from the transcripts):

| Agent | Peak context | Output |
| --- | --- | --- |
| Lead sessions | 150-227 | 36-87 |
| Workers | 55-239 | 4-48 |
| Verifiers | 60-78 | 4-10 |
Largest worker: T-I9-05-2 239k. The lead passed the aim of 200k in two sessions.

## Usage limit
No pause at 90 % recorded. On 2026-12-16: 5-hour 8 %, 7-day 26 %.
