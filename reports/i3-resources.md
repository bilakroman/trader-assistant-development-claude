# Iteration 3: resources

Measured on the target laptop (4 cores, 56 GB disk), 2026-11-24. Owner decision for AC-I3-19: the import time and the memory are recorded only, they are not pass/fail thresholds.

## AC-I3-19 on one real file (owner instruction: one file, EURUSD)

File `EURUSD_M1_utc.csv` from the owner's `histdata/merged` directory (read-only mount, `HISTDATA_INSTRUMENTS=EURUSD`), project `ta-test-19`, replay at the default speed (5 candles per second), strategy `demo-h1-direction`.

| Item | Result |
| --- | --- |
| Data lines in the file | 695 513 (695 514 lines with the header) |
| First import | 695 513 rows inserted, 0 updated, 0 unchanged; 46.4 s wall time including the image build |
| Second import | 0 inserted, 0 updated, 695 513 unchanged; 14.9 s |
| Database size after import | 84 MB (`market_data`); 85 MB after the replay (4 597 aggregated candles stored) |
| Replay | `source` `histdata`, state `running`, cursor 2025-01-03T00:48Z after 5 min, data range 2025-01-01T22:00Z .. 2026-11-13T21:58Z |
| Strategy events stored | 24 events in 5 minutes (at least one required) |
| Time per file | 46 s with the build, under the 90 s target; the target was not a threshold |

Not done: the other six files (owner restricted the check to one file); the import time and database size for all seven files are therefore extrapolated only: about 7 x 85 MB = 600 MB of database, not measured.

## Memory (peak of samples every 20 s during the 5-minute replay and the import, `docker stats`)

| Container | Peak |
| --- | --- |
| kafka | 363 MiB |
| postgres | 113 MiB |
| rabbitmq | 101 MiB |
| alloy | 79 MiB |
| gateway | 79 MiB |
| strategy-execution | 74 MiB |
| grafana | 74 MiB |
| loki | 72 MiB |
| strategy-management | 39 MiB |
| strategy-outcomes | 37 MiB |
| prometheus | 31 MiB |
| strategy-outcomes-worker | 21 MiB |
| strategy-management-worker | 20 MiB |
| market-data | 15 MiB |
| redis | 8 MiB |
| web | 6 MiB |

No container was killed for memory. Earlier (T-I3-06, fixture replay): strategy-execution 65 MiB of 384, market-data 8.6 of 128, web 6.2 of 48.

## CPU load (1-minute average, D-057 target at most 4, peaks up to 5)

| Phase | Load |
| --- | --- |
| Idle | 0.0 to 1.3 |
| 5-minute replay of the real file | at most 3.2 |
| Fast acceptance set (`make acceptance`, 32 min) | 3.9 at the end of the final run, 4.95 at the end of the earlier run; the load during the run was not sampled |
| Regression (`make acceptance-regression`, 97 min) | 1.1 to 1.4 at the end |
| Earlier incidents | peaks of 5.6 to 10 during image builds and teardown in T-I3-01 and T-I3-06 verification, before the host lock was used for every heavy job |

## Disk

Free space at the start: about 17 GB. Lowest recorded: 12 GB (during the real-file run with the image set built). After removing the own test project: 13 GB. The 5 GB stop threshold was never reached. Nothing was deleted from the disk except own test projects (`ta-test-*`, `down -v`); the acceptance suite leaves the `ta-test` stack stopped with its volumes.

## Lead's view for iteration 4

- The acceptance suite leaves a running `ta-test` project; the next test stack then fails on the port offset. The suite should stop its own project at the end.
- The fast set takes 32 minutes (target 15), mostly `make lint` (8 minutes) and the five strategy scenarios.
- Import of one real file is fast enough for the working stack; a measurement of all seven files is still open.
