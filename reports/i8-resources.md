# Iteration 8 resources (lead, 2026-12-12)

## Host
- Load (collector file of 2026-12-12, 14:16-19:05 CET, 1159 samples): load1 max 6.35, mean 1.55; above 5 for 75 s in
  total, 30 s at most in a row; never above 7. Within the rule of D-082; the critical signal did not fire.
- MemAvailable min 3457 MiB of about 5.8 GiB; swap at most 15 MiB.
- Disk free: 11 GB at the start, 9.5 GB at the end.

## Heavy runs of T-I8-08 (one at a time)
| Run | Ends (CET) | Duration | load1 max / mean |
| --- | --- | --- | --- |
| acceptance-dev market-data | 18:23 | 13 min | 3.39 / 2.17 |
| acceptance-dev strategy-execution | 18:39 | 16 min | 4.07 / 2.04 |
| acceptance-dev gateway | 18:46 | 7 min | 4.18 / 1.61 |
| acceptance-dev web | 19:02 | 16 min | 2.21 / 0.87 |
| dev-up, dev-leave | 19:05 | 3 min | 5.08 / 3.05 |

## Agents
18 workers and verifiers, at most 3 at once; Sonnet 5.5, one trial verifier on Haiku 5.5; no Opus. Lead: Sonnet 5.5.
Context at its largest and output tokens, from the transcripts (thousands):

| Agent | Peak context | Output |
| --- | --- | --- |
| Workers | 67-247 | 6-57 |
| Verifiers (Sonnet) | 52-128 | 2-21 |
| Verifier (Haiku) | 59 | 10 |

The largest: T-I8-02-1 247k; two workers of wave 1 196-198k (findings 8).

## Usage limit
33 % of the 5-hour limit at 14:39 CET (previous window), 65 % at 19:05 (window resets 20:00 CET), 7-day 64 %. The pause
threshold was not reached.
