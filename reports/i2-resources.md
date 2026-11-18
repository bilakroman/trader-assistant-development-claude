tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v /home/roman/Documents/projects/trading/ta-worktrees/T-I2-10/tools/measure:/app:ro -w /app python:3.12.16-slim python -m measure
| container                                     | mem avg MiB | mem max MiB | mem limit MiB | cpu avg % | cpu max % | cpu limit |
| --------------------------------------------- | ----------- | ----------- | ------------- | --------- | --------- | --------- |
| trader-assistant-alloy-1                      | 74.6        | 74.6        | 128           | 5.2       | 10.9      | 0.25      |
| trader-assistant-gateway-1                    | 82.5        | 90.3        | 192           | 17.6      | 33.9      | 0.50      |
| trader-assistant-grafana-1                    | 82.8        | 82.8        | 192           | 2.3       | 9.5       | 0.50      |
| trader-assistant-kafka-1                      | 434.4       | 486.2       | 640           | 92.2      | 122.6     | 1.00      |
| trader-assistant-kafka-init-1                 | -           | -           | 256           | -         | -         | 0.50      |
| trader-assistant-loki-1                       | 77.4        | 77.4        | 192           | 12.8      | 15.9      | 0.50      |
| trader-assistant-market-data-1                | 18.8        | 18.8        | 96            | 10.2      | 14.2      | 0.50      |
| trader-assistant-postgres-1                   | 46.9        | 49.0        | 320           | 7.9       | 14.0      | 0.50      |
| trader-assistant-prometheus-1                 | 36.4        | 36.4        | 192           | 2.9       | 7.3       | 0.50      |
| trader-assistant-rabbitmq-1                   | 127.1       | 167.0       | 320           | 31.0      | 61.8      | 0.50      |
| trader-assistant-rabbitmq-init-1              | -           | -           | 64            | -         | -         | 0.25      |
| trader-assistant-redis-1                      | 11.0        | 11.2        | 64            | 3.8       | 12.0      | 0.25      |
| trader-assistant-strategy-execution-1         | 72.9        | 78.8        | 384           | 14.5      | 50.8      | 1.00      |
| trader-assistant-strategy-management-1        | 37.8        | 37.8        | 160           | 2.1       | 10.9      | 0.50      |
| trader-assistant-strategy-management-worker-1 | 20.4        | 20.4        | 96            | 3.8       | 8.7       | 0.25      |
| trader-assistant-strategy-outcomes-1          | 40.3        | 44.4        | 160           | 0.7       | 4.0       | 0.50      |
| trader-assistant-strategy-outcomes-worker-1   | 21.9        | 22.1        | 96            | 4.2       | 8.2       | 0.25      |
| trader-assistant-web-1                        | 7.3         | 7.3         | 48            | 0.2       | 1.3       | 0.25      |
