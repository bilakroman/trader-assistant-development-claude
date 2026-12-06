# Iteration 6: resources
Lead: Claude Sonnet 5.5. Date: 2026-12-06. Sources: collector CSV `~/.claude/dev-monitoring/load-2026-12-06-i6.csv` (1154 rows, 15 s, 12:30-17:23 UTC), `reports/T-I6-01.md`, `reports/T-I6-02.md`, runs of T-I6-04 (logs `/tmp/ta-i6/04/`).

## Host
| Item | Value |
| --- | --- |
| Load1 mean / peak | 1.46 / 12.58 (17:16:47 UTC, run of AC-I6-01 on the integrated code) |
| Rows above 5 / 7 / 10 | 78 / 56 / 15; longest run in a row 33 / 30 / 5 rows (about 8 / 7.5 / 1.3 min); the 30 rows above 7 are 15:03-15:10 UTC (whole-stack dev run of T-I6-02-4); the peak 12.58 is a host stall of 67 s at 17:16 UTC during the AC-I6-01 run (finding 15) |
| MemAvailable minimum | 3105 MiB of 5926 MiB; swap used peak 11520 KiB |
| Disk | 9.4 GB free at start, 8.9 GB after the T-I6-04 builds (84 %); nothing deleted |
| Usage limit | 5 h window 59-60 % at T-I6-04, no pause |
| Memory budget | whole stack 3376 MiB of limits (permanent), 3696 MiB with the dev overlay; compose limits unchanged (AC-I6-11) |

## Time blocks of real runs
Run 20261206T171331Z-strategy-outcomes (integrated code, PASS, 262.7 s in the journal, summary 267 s):

    block                            n  seconds  share %      load1 mean  load1 peak  mem_used mean MiB  mem_used peak MiB
    image-build                      1      8.0      3.0            3.82        3.82               1400               1400
    acceptance-lint                  1     17.8      6.8            3.33        3.33               1481               1481
    secrets                          1      3.1      1.2  3.19 (nearest)        3.33               1509               1538
    start                            1     40.9     15.6            2.82        3.04               1631               1774
    wait-ready                       1     14.6      5.5            3.30        3.30               1765               1765
    checks:main                      1     76.3     29.0            7.31       12.58               1862               1960
    failure:stop-outcomes-worker     1     73.7     28.0           12.58       12.58               1908               1908
    restart:start-outcomes-worker    1      7.4      2.8  7.96 (nearest)        7.98               1864               1883
    operation:collect-service-facts  1      8.2      3.1  7.31 (nearest)        7.93               1922               1960
    operation:collect-containers     1      1.2      0.5  6.69 (nearest)        6.69               1960               1960
    stop-cleanup                     1      9.2      3.5  6.02 (nearest)        6.69               1637               1960
    unaccounted                             2.5      0.9             n/a         n/a                n/a                n/a
    load: collector rows by UTC time; (nearest) marks a block shorter than the collector interval

Dev run 20261206T171955Z-dev-strategy-outcomes (PASS, 172.1 s, summary 177 s):

    block                            n  seconds  share %
    image-build                      1      5.3      3.1
    acceptance-lint                  1     23.5     13.6
    compose-check                    1      2.5      1.5
    secrets                          1      3.4      2.0
    start                            1     43.0     25.0
    wait-ready                       1     12.3      7.2
    checks:main                      1     54.4     31.6
    failure:stop-outcomes-worker     1      1.5      0.9
    restart:start-outcomes-worker    1      8.6      5.0
    operation:collect-service-facts  1      7.7      4.5
    stop-cleanup                     1      8.5      4.9
    unaccounted                             1.5      0.9

Earlier set run (T-I6-01, run a, 147 s): see `reports/T-I6-01.md` (blocks and load per block). The unaccounted time is 0.9 % in both T-I6-04 runs.

## Memory per part (T-I6-02, docker stats after readiness, MiB used / limits)
Infrastructure 530 / 1728; observability 460 / 704; strategy-outcomes part 464 / 1440; strategy-management 552 / 1824; market-data 436 / 1408; strategy-execution 567 / 2176; gateway 527 / 1664; web 536 / 1712; whole dev stack 1238 / 3696. Service set run peak: 478 MiB (set), 463 MiB (dev run).

## CI
Push CI of PR merges: 47656041198, 47671076778, 47673462795, all success; none failed, no re-run. AC-I6-06 on 47673462795: `make ci-times` exit 0, 36 step rows (`/tmp/ta-i6/04/ci-times.csv`).

## Images (AC-I6-16)
Builds of six prod images from main and integration/i6 on one builder: both finished with the cache warm; `Config` fields identical.
