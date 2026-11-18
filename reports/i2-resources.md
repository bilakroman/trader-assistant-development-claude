tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 67.0        | 67.0        | 128           | 5.6       | 14.5      | 0.25      |
| trader-assistant-gateway-1                    | 81.8        | 82.3        | 192           | 17.4      | 42.0      | 0.50      |
| trader-assistant-grafana-1                    | 75.1        | 75.1        | 192           | 1.8       | 6.4       | 0.50      |
| trader-assistant-kafka-1                      | 383.8       | 388.7       | 640           | 41.8      | 44.3      | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 73.9        | 73.9        | 192           | 12.9      | 19.1      | 0.50      |
| trader-assistant-market-data-1                | 19.0        | 19.2        | 96            | 9.5       | 14.6      | 0.50      |
| trader-assistant-postgres-1                   | 38.8        | 39.2        | 320           | 8.0       | 17.0      | 0.50      |
| trader-assistant-prometheus-1                 | 32.5        | 32.5        | 192           | 3.5       | 11.5      | 0.50      |
| trader-assistant-rabbitmq-1                   | 97.1        | 99.0        | 320           | 5.8       | 12.3      | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 10.5        | 10.8        | 64            | 5.5       | 12.9      | 0.25      |
| trader-assistant-strategy-execution-1         | 68.4        | 79.0        | 384           | 15.7      | 68.6      | 1.00      |
| trader-assistant-strategy-management-1        | 37.6        | 37.6        | 160           | 0.4       | 2.4       | 0.50      |
| trader-assistant-strategy-management-worker-1 | 21.5        | 27.5        | 96            | 2.6       | 4.8       | 0.25      |
| trader-assistant-strategy-outcomes-1          | 40.3        | 45.2        | 160           | 3.1       | 16.0      | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 20.5        | 20.5        | 96            | 1.9       | 3.8       | 0.25      |
| trader-assistant-web-1                        | 7.1         | 7.1         | 48            | 0.5       | 3.0       | 0.25      |
