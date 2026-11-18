tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 69.2        | 69.2        | 128           | 5.2       | 12.1      | 0.25      |
| trader-assistant-gateway-1                    | 101.4       | 103.1       | 192           | 13.0      | 22.0      | 0.50      |
| trader-assistant-grafana-1                    | 78.7        | 78.7        | 192           | 2.6       | 8.9       | 0.50      |
| trader-assistant-kafka-1                      | 389.8       | 389.9       | 640           | 43.7      | 53.6      | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 75.7        | 75.7        | 192           | 10.3      | 17.6      | 0.50      |
| trader-assistant-market-data-1                | 15.5        | 15.5        | 96            | 8.5       | 12.5      | 0.50      |
| trader-assistant-postgres-1                   | 37.1        | 37.1        | 320           | 6.5       | 13.3      | 0.50      |
| trader-assistant-prometheus-1                 | 31.7        | 31.7        | 192           | 3.3       | 14.0      | 0.50      |
| trader-assistant-rabbitmq-1                   | 123.8       | 157.4       | 320           | 41.2      | 62.1      | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 10.9        | 10.9        | 64            | 3.2       | 9.0       | 0.25      |
| trader-assistant-strategy-execution-1         | 71.4        | 78.5        | 384           | 18.6      | 64.6      | 1.00      |
| trader-assistant-strategy-management-1        | 37.2        | 37.2        | 160           | 1.0       | 5.6       | 0.50      |
| trader-assistant-strategy-management-worker-1 | 20.2        | 20.2        | 96            | 4.2       | 10.2      | 0.25      |
| trader-assistant-strategy-outcomes-1          | 39.5        | 39.5        | 160           | 2.9       | 8.8       | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 21.5        | 21.5        | 96            | 1.3       | 1.5       | 0.25      |
| trader-assistant-web-1                        | 6.7         | 6.7         | 48            | 0.0       | 0.0       | 0.25      |
