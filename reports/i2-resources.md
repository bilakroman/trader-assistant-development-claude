tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 79.1        | 92.4        | 128           | 5.4       | 11.3      | 0.25      |
| trader-assistant-gateway-1                    | 101.4       | 102.0       | 192           | 16.1      | 22.7      | 0.50      |
| trader-assistant-grafana-1                    | 81.8        | 81.8        | 192           | 1.5       | 4.2       | 0.50      |
| trader-assistant-kafka-1                      | 391.9       | 394.0       | 640           | 58.2      | 96.6      | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 77.3        | 77.6        | 192           | 11.9      | 16.2      | 0.50      |
| trader-assistant-market-data-1                | 18.1        | 18.4        | 96            | 10.6      | 16.5      | 0.50      |
| trader-assistant-postgres-1                   | 38.9        | 39.1        | 320           | 6.8       | 12.3      | 0.50      |
| trader-assistant-prometheus-1                 | 33.1        | 33.1        | 192           | 3.0       | 9.3       | 0.50      |
| trader-assistant-rabbitmq-1                   | 96.0        | 96.3        | 320           | 4.5       | 9.8       | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 9.5         | 9.5         | 64            | 5.6       | 12.9      | 0.25      |
| trader-assistant-strategy-execution-1         | 69.6        | 77.2        | 384           | 23.6      | 76.6      | 1.00      |
| trader-assistant-strategy-management-1        | 37.1        | 37.1        | 160           | 2.9       | 9.6       | 0.50      |
| trader-assistant-strategy-management-worker-1 | 21.4        | 27.5        | 96            | 4.3       | 9.7       | 0.25      |
| trader-assistant-strategy-outcomes-1          | 39.2        | 39.2        | 160           | 1.9       | 10.9      | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 21.3        | 21.3        | 96            | 3.5       | 9.6       | 0.25      |
| trader-assistant-web-1                        | 6.7         | 6.7         | 48            | 4.3       | 9.6       | 0.25      |
