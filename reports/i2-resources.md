tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 63.1        | 70.2        | 128           | 2.0       | 4.7       | 0.25      |
| trader-assistant-gateway-1                    | 102.2       | 102.3       | 192           | 13.3      | 25.2      | 0.50      |
| trader-assistant-grafana-1                    | 69.5        | 69.5        | 192           | 0.3       | 0.6       | 0.50      |
| trader-assistant-kafka-1                      | 385.8       | 385.8       | 640           | 9.9       | 15.4      | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 82.4        | 88.1        | 192           | 3.6       | 7.4       | 0.50      |
| trader-assistant-market-data-1                | 17.0        | 17.0        | 96            | 3.0       | 7.3       | 0.50      |
| trader-assistant-postgres-1                   | 38.8        | 38.8        | 320           | 4.8       | 10.8      | 0.50      |
| trader-assistant-prometheus-1                 | 32.6        | 32.8        | 192           | 2.1       | 8.9       | 0.50      |
| trader-assistant-rabbitmq-1                   | 96.8        | 98.1        | 320           | 6.9       | 25.5      | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 8.3         | 8.3         | 64            | 0.9       | 1.1       | 0.25      |
| trader-assistant-strategy-execution-1         | 65.1        | 71.0        | 384           | 7.7       | 36.4      | 1.00      |
| trader-assistant-strategy-management-1        | 37.0        | 37.0        | 160           | 2.6       | 7.1       | 0.50      |
| trader-assistant-strategy-management-worker-1 | 21.3        | 27.1        | 96            | 1.9       | 6.6       | 0.25      |
| trader-assistant-strategy-outcomes-1          | 36.9        | 36.9        | 160           | 2.3       | 8.6       | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 19.8        | 19.8        | 96            | 0.3       | 0.5       | 0.25      |
| trader-assistant-web-1                        | 6.8         | 6.9         | 48            | 2.2       | 7.2       | 0.25      |
