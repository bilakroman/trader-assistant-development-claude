# Iteration 6: findings for the iteration results
Collected by the lead during the iteration; copied into `reports/i6-summary.md` at the end. The documentation repository takes them from the results (no separate message per case).

| # | Case | Where found | What happened | Decision / action | For the documentation repository | Consequences (time lost or other) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Package carries no `CATALOG.md` rows for the new ids (same as i5 case 3) | T-I6-00 | `make acceptance-selftest` fails on the clean `integration/i6`: ids AC-I6-01 .. 17 and NC-I6-01 .. 05 have no row. Each task adds the rows of its own ids, so the self-check of T-I6-01 could not pass | Precedent CR-T-I5-03-1 (owner, option 1): the brief T-I6-01-1 adds the rows of **all** new ids (mode `gate`), each later brief refines its own rows | Carry the rows of the new ids in the package, or name in the tasks that the first task adds all | none yet |
| 2 | Load collector default tag is `i5` | T-I6-00 | `make load-collector-start` wrote `load-2026-12-06-i5.csv` | Restarted at once with `LOAD_TAG=i6` (file `load-2026-12-06-i6.csv`); the monitor runs with the same tag | The default tag of the tool should not name an iteration; the package should say which tag the iteration uses | none |
| 3 | Disk is tight | T-I6-00 | 9.4 GB free of 56 GB (83 %) at the start; six permanent dev images and the test images come on top | Disk is logged per heavy job; nothing is deleted without the owner | Estimate the disk need of permanent dev images in the package | none yet |
