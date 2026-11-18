| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | PASS | 199.0 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 6.4 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 11.6 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 405.9 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 42.0 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | PASS | 60.4 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 69.1 s | stop the run, start another |
| AC-I2-08 | PASS | 103.6 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 433.7 s | make down && make up with an active run |
| AC-I2-10 | PASS | 195.9 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 82.7 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 60.9 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | PASS | 19.5 s | every observed payload validates |
| AC-I2-14 | PASS | 156.5 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 49.0 s | limits and memory after 10 minutes |
| AC-I2-17 | PASS | 244.4 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | PASS | 181.7 s | administrator access |
| AC-I2-20 | PASS | 158.4 s | markers across timeframes |
| AC-I2-21 | PASS | 170.0 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.4 s | invalid run start requests |
| NC-I2-03 | PASS | 0.2 s | stop of an unknown run |
| NC-I2-04 | PASS | 64.5 s | run process killed |
| NC-I2-05 | PASS | 90.5 s | outcomes worker stopped |
| NC-I2-06 | PASS | 7.1 s | malformed command |
| NC-I2-07 | PASS | 257.4 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.1 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 6.7 s | (I1) open the page |
| AC-I1-03 | PASS | 18.0 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.8 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.1 s | (I1) every payload validates |
| AC-I1-11 | PASS | 218.8 s | (I1) restart with other generator settings |
| total | PASS | 3315.5 s | AC-I2-16, 18: not run |
