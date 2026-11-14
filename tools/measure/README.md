# measure

`make measure` samples every container of the compose project and prints memory and CPU
(average and maximum over the sampling window) next to the configured limits.

The work is split so that no container touches the Docker socket (AGENTS.md rule 9):

1. `sample.sh` runs on the host. It reads limits with `docker inspect` and takes
   `MEASURE_SAMPLES` (default 6) snapshots with `docker stats`, `MEASURE_INTERVAL_S` (default 5)
   seconds apart, and writes JSON lines.
2. `python -m measure` runs in a plain Python container, reads those lines on stdin and prints the
   table. It has no Docker access.

Example for the 5-minute window of AC-I1-09: `MEASURE_SAMPLES=60 MEASURE_INTERVAL_S=5 make measure`.
