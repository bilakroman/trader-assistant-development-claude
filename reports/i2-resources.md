# Iteration 2 resources

Measured by `make measure` (AC-I2-15) inside the full acceptance run C of T-I2-10 (integration commit `1adfd4a`,
31/31 checks passed), with an active run at least 10 minutes old. Host: the development VM, 6 cores (the target
laptop has 2-3). Default configuration from `deploy/.env.example`. CPU percentages are of one core.

| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| alloy                      | 60.2        | 60.2        | 128           | 8.9       | 13.9      | 0.25      |
| gateway                    | 102.0       | 102.4       | 192           | 22.7      | 32.8      | 0.50      |
| grafana                    | 71.6        | 71.7        | 192           | 2.8       | 8.2       | 0.50      |
| kafka                      | 379.8       | 381.6       | 640           | 61.5      | 86.4      | 1.00      |
| kafka-init                 | -           | -           | 256           | -         | -         | 0.50      |
| loki                       | 72.1        | 78.0        | 192           | 12.1      | 23.6      | 0.50      |
| market-data                | 18.4        | 19.1        | 96            | 10.8      | 16.1      | 0.50      |
| postgres                   | 39.3        | 39.3        | 320           | 4.8       | 7.6       | 0.50      |
| prometheus                 | 31.2        | 31.2        | 192           | 2.2       | 7.6       | 0.50      |
| rabbitmq                   | 94.9        | 96.4        | 320           | 12.3      | 20.4      | 0.50      |
| rabbitmq-init              | -           | -           | 64            | -         | -         | 0.25      |
| redis                      | 11.0        | 11.0        | 64            | 4.2       | 10.2      | 0.25      |
| strategy-execution         | 65.1        | 65.3        | 384           | 10.0      | 19.9      | 1.00      |
| strategy-management        | 38.6        | 43.6        | 160           | 1.0       | 3.2       | 0.50      |
| strategy-management-worker | 20.1        | 20.1        | 96            | 3.4       | 6.4       | 0.25      |
| strategy-outcomes          | 37.5        | 37.5        | 160           | 0.1       | 0.2       | 0.50      |
| strategy-outcomes-worker   | 21.5        | 21.5        | 96            | 2.4       | 5.8       | 0.25      |
| web                        | 7.2         | 7.2         | 48            | 0.3       | 2.1       | 0.25      |

## Compared with iteration 1 (`reports/i1-resources.md`)

| | Iteration 1 | Iteration 2 |
| --- | --- | --- |
| Long-running containers | 5 | 16 (18 rows incl. the one-shot `kafka-init`, `rabbitmq-init`) |
| Memory, sum of averages | about 524 MiB | about 1071 MiB |
| Memory, sum of peaks | about 577 MiB | about 1086 MiB |
| Sum of memory limits (long-running) | 1808 MiB | 3280 MiB |
| CPU, sum of averages | about 0.67 core | about 1.6 cores |

| Container | I1 avg / limit MiB | I2 avg / limit MiB | Note |
| --- | --- | --- | --- |
| kafka | 412.8 / 640 | 379.8 / 640 | lower; still the largest container (59 % of its limit) |
| gateway | 44.5 / 256 | 102.0 / 192 | sessions, Redis client, two more proxies and the `runs` channel; limit lowered to 192 by design |
| market-data | 8.3 / 96 | 18.4 / 96 | PostgreSQL store, M5/M15 aggregation |
| strategy-execution | 54.6 / 768 | 65.1 / 384 | command-driven runs; limit halved by design |
| web | 3.5 / 48 | 7.2 / 48 | |

Notes
- No container exceeds its memory limit; the closest are kafka (60 % of its limit at peak), gateway (53 %) and alloy
  (47 %). In the T-I2-09 measurement alloy reached 107 of 128 MiB (83 %), so alloy is the container to watch.
- New in iteration 2 and together about 500 MiB: observability (grafana, loki, prometheus, alloy: 235 MiB),
  rabbitmq 95, postgres 39, redis 11, strategy-management with its worker 59, strategy-outcomes with its worker 59.
- The memory sum (about 1.1 GiB) stays well inside the 4 GiB available for containers on the target laptop.
- CPU: kafka averages 0.6 core and is the largest consumer, then gateway 0.23 and rabbitmq 0.12. The measurement runs
  while the acceptance checks publish and consume, so these are loaded, not idle, figures.
- Host load (not container CPU) is the open point of this iteration: see "CPU picture" in `reports/i2-summary.md`.
