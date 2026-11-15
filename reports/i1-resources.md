# Iteration 1 resources

Measured by `make measure` (host `docker stats` samples, formatted in a container without the Docker socket),
taken by AC-I1-09 of the final `make acceptance` run on the target laptop on 2026-11-15, branch `task/T-I1-08`, after
the stack had been running for 597 s (minimum required: 300 s). Default configuration from `deploy/.env.example`.

| container | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --- | --- | --- | --- | --- | --- | --- |
| gateway | 44.5 | 44.7 | 256 | 1.3 | 2.0 | 0.50 |
| kafka | 412.8 | 458.6 | 640 | 55.1 | 103.9 | 1.00 |
| kafka-init | - | - | 256 | - | - | 0.50 |
| market-data | 8.3 | 8.3 | 96 | 2.2 | 6.1 | 0.50 |
| strategy-execution | 54.6 | 62.3 | 768 | 8.9 | 26.3 | 1.00 |
| web | 3.5 | 3.5 | 48 | 0.0 | 0.0 | 0.25 |

CPU percentages are of one core, so the limit 1.00 is 100 %.

Notes
- Total memory of the running stack: about 524 MiB average, 577 MiB at peak, against limits that add up to
  1808 MiB for the long-running containers (2064 MiB with the one-shot `kafka-init`): well inside the 4 GiB
  available for containers on the laptop.
- `kafka-init` creates the topics and exits with 0 before the measurement, so it has no samples.
- Kafka is the only container near its limits: memory at 72 % of its limit on peak; its CPU peak of 103.9 % is a
  short burst during the acceptance checks (the measurement runs inside `make acceptance`, while the checks publish
  and consume) and is at the 1.0 CPU quota within sampling jitter of `docker stats`. In plain running without the
  test load the T-I1-06 measurement after 6 minutes showed kafka at 433 MiB.
- strategy-execution keeps a large margin (62 of 768 MiB): the limit is sized for the run process plus the
  supervisor, and one strategy uses little.
- The acceptance container (1 GiB, 1 CPU) runs only during `make acceptance` and is not part of the stack.
