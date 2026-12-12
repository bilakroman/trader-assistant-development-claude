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

## Result and background use

A table on stdout (container, memory average, maximum and limit, CPU average, maximum and limit); no file.
`make measure PROJECT=<project>` picks another project (for example `ta-dev`). Exit 0; `no containers of this
project` ends with 1 (`make` exits 2). The default window is about half a minute or more; a long window
(`MEASURE_SAMPLES`) may run in the background.
