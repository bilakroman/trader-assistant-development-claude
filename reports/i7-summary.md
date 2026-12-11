# Iteration 7 summary (lead, 2026-12-11)
Status: all tasks merged into `integration/i7` (head 5a529ee); records on `records/i7`; not merged into `main` (the owner's acceptance of the iteration is pending).

## Result
- T-I7-01 .. 05 merged (PR #88-#91), T-I7-06-2 merged (PR #92, owner remark of the live check).
- AC-I7-14 PASS (dev acceptance of market-data, strategy-execution, gateway; web: see below), AC-I7-17 PASS.
- AC-I7-15 PASS: whole EURUSD history (695513 candles, 2025-01-01 .. 2026-11-13) at `REPLAY_CANDLES_PER_SECOND=0` with `market-structure`: peak memory of `strategy-execution` 189.4 MiB of 384 MiB, no restart, no OOM (`/tmp/ta-i7/lead/mem.log`).
- AC-I7-18 PARTIAL: events per timeframe of the whole period at multiplier 1.5 (speed 0): H1 330 levels / 600 extremes / 330 candidates / 6 breaks; M5 2961 / 1318 / 1656 / 49; M3 4935 / 1773 / 2366 / 75 (created markers; 37576 events). Other multipliers, missed/late versions and recoveries: not collected (findings 15, 16).
- AC-I7-19 DONE by the owner: first check (markers correct, remarks), then, after PR #92, the repeat is confirmed. The owner has doubts about the correctness of the markup and will analyse them outside the iteration.
- Web set: 12 passed, 14 failed because the protected checks expect all markers on every chart timeframe (CR-T-I7-06-2, finding 13).

## Open
- CR-T-I7-06-1 item 2 (lows under the candle, `details.marker_side`, contract 1.5.0): separate iteration.
- CR-T-I7-06-2: the web acceptance checks and `ws-protocol.md` "Placement".
- AC-I7-18 data of late and missed versions.
- The owner's doubts about the markup.

Findings: `reports/i7-findings.md` (19 rows). Resources: `reports/i7-resources.md`.
