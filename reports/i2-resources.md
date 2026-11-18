tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 60.2        | 60.2        | 128           | 8.9       | 13.9      | 0.25      |
| trader-assistant-gateway-1                    | 102.0       | 102.4       | 192           | 22.7      | 32.8      | 0.50      |
| trader-assistant-grafana-1                    | 71.6        | 71.7        | 192           | 2.8       | 8.2       | 0.50      |
| trader-assistant-kafka-1                      | 379.8       | 381.6       | 640           | 61.5      | 86.4      | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 72.1        | 78.0        | 192           | 12.1      | 23.6      | 0.50      |
| trader-assistant-market-data-1                | 18.4        | 19.1        | 96            | 10.8      | 16.1      | 0.50      |
| trader-assistant-postgres-1                   | 39.3        | 39.3        | 320           | 4.8       | 7.6       | 0.50      |
| trader-assistant-prometheus-1                 | 31.2        | 31.2        | 192           | 2.2       | 7.6       | 0.50      |
| trader-assistant-rabbitmq-1                   | 94.9        | 96.4        | 320           | 12.3      | 20.4      | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 11.0        | 11.0        | 64            | 4.2       | 10.2      | 0.25      |
| trader-assistant-strategy-execution-1         | 65.1        | 65.3        | 384           | 10.0      | 19.9      | 1.00      |
| trader-assistant-strategy-management-1        | 38.6        | 43.6        | 160           | 1.0       | 3.2       | 0.50      |
| trader-assistant-strategy-management-worker-1 | 20.1        | 20.1        | 96            | 3.4       | 6.4       | 0.25      |
| trader-assistant-strategy-outcomes-1          | 37.5        | 37.5        | 160           | 0.1       | 0.2       | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 21.5        | 21.5        | 96            | 2.4       | 5.8       | 0.25      |
| trader-assistant-web-1                        | 7.2         | 7.2         | 48            | 0.3       | 2.1       | 0.25      |
