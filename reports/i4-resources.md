# Iteration 4: resources

Measured on the target laptop (4 cores, 5 GiB RAM, 56 GB disk) in the final `make acceptance-all` on 52d8657
(2026-11-30, ta-worktrees/gate-i4, log `ta-worktrees/acceptance-logs/T-I4-10/acceptance-all.log`). Load and memory
are the samples every 15 s of each set's own `load.log` (`tests/acceptance/.runs/<set>/load.log`); memory is the sum
of the set's project containers.

## Load and memory per set

| Set | Duration | Peak load (1 min) | Mean load | Peak memory of the project |
| --- | --- | --- | --- | --- |
| market-data | 9:07 | 2.20 | 1.52 | 584 MiB |
| strategy-execution | 8:36 | 1.87 | 1.15 | 750 MiB |
| strategy-management | 8:46 | 2.25 | 1.37 | 541 MiB |
| strategy-outcomes | 1:29 | 1.52 | 1.18 | 427 MiB |
| gateway | 5:55 | 1.49 | 0.91 | 632 MiB |
| web | 13:15 | 2.50 | 0.90 | 454 MiB |
| system | 37:35 | 8.71 | 3.63 | 1 622 MiB |
| full run (`acceptance-all`) | 84:58 | 8.71 (system) | | 1 622 MiB (system) |

Every service set stays under the owner's load target of 3 (D-057: at most 4, peaks up to 5). The system set peaks
at 8.71 during its build and start; the owner accepted such peaks for the whole-stack system set only. Other heavy jobs
of the iteration: `make audit` + `make lint` ended at load 1.77; the earlier per-set runs of T-I4-04 peaked at 5.23
while building images (before the build was moved into its own locked step).

## Images

Before: list of T-I4-03 (`ta-worktrees/i4-03-images-before.txt`, 66 tags, 2026-11-27). After:
`ta-worktrees/acceptance-logs/T-I4-10/images-after.txt` (69 tags, 2026-11-30; `docker system df`: 66 images,
13.58 GB, 6.89 GB reclaimable). Nothing was deleted.

New during the iteration (3):

| Image | Size | Why |
| --- | --- | --- |
| trader-assistant/gateway:local | 412 MB | `image:` names of T-I4-03 (AC-I4-02) |
| trader-assistant/strategy-execution:local | 221 MB | same |
| koalaman/shellcheck:v0.10.0 | 19.3 MB | lint of the tool scripts |

No image named after a project was created in iteration 4 (AC-I4-02). Old duplicates from iterations 1 .. 3, all
present before this iteration, for the owner's decision on deletion (AC-I4-16 c):

| Image | Size |
| --- | --- |
| ta-test-gateway, ta-test-06-, -07-, -08f-, -19-, -fx-, -v06-gateway:latest (7 tags) | 412 MB each (shared layers) |
| ta-test-strategy-execution and the same six prefixes (7 tags) | 221 MB each (shared layers) |
| trader-assistant-gateway:latest | 412 MB |
| trader-assistant-strategy-execution:latest | 221 MB |

Owner decision 2026-11-30 (AC-I4-16 c): the 16 tags above deleted by the lead (`docker rmi`, no container used them;
16 untagged and deleted, 53 tags left). Disk freed is small: their layers are shared with the `trader-assistant/*:local`
images. Missed in the list above and left for the owner's decision: `ta-work-sim-gateway:latest`,
`ta-work-sim-strategy-execution:latest` (present before iteration 4; the latter rebuilt 2026-11-28 by a project named
`ta-work-sim`) and `ta-i3-07/gateway:patched` (iteration 3).

The `trader-assistant-dev-*:local`, `trader-assistant-contracts:local`, `-secrets`, `-pip-audit`, `-govulncheck`
images are the toolchain images of `make lint`/`test`/`audit` (T-I4-01), not duplicates.

## Disk

Free at the start 15 GB (2026-11-27), lowest 11 GB (from 2026-11-29 to the end). The 5 GB stop threshold was never
reached. Nothing outside the working copies and the own `ta-test*` projects was deleted.
