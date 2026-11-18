| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | PASS | 194.5 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 8.5 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 13.7 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 377.8 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 41.7 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | PASS | 63.3 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 69.3 s | stop the run, start another |
| AC-I2-08 | PASS | 104.6 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 437.3 s | make down && make up with an active run |
| AC-I2-10 | FAIL | 60.2 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 78.5 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 56.5 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | PASS | 20.1 s | every observed payload validates |
| AC-I2-14 | PASS | 135.3 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 47.7 s | limits and memory after 10 minutes |
| AC-I2-17 | PASS | 240.4 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | PASS | 172.3 s | administrator access |
| AC-I2-20 | PASS | 157.6 s | markers across timeframes |
| AC-I2-21 | PASS | 163.5 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.7 s | invalid run start requests |
| NC-I2-03 | PASS | 0.2 s | stop of an unknown run |
| NC-I2-04 | PASS | 66.2 s | run process killed |
| NC-I2-05 | PASS | 142.0 s | outcomes worker stopped |
| NC-I2-06 | PASS | 5.3 s | malformed command |
| NC-I2-07 | PASS | 236.8 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.3 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 10.1 s | (I1) open the page |
| AC-I1-03 | PASS | 23.1 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.8 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.1 s | (I1) every payload validates |
| AC-I1-11 | PASS | 206.2 s | (I1) restart with other generator settings |
| total | FAIL | 3134.7 s | AC-I2-16, 18: not run |

AC-I2-10 FAIL:
    ion_status == "connected",
                    PAGE_LOAD_BUDGET_S,
                    "the chart",
                )
                page.mark_as_loaded()
                trigger = threading.Thread(target=bridge.request, args=("ac10-restart-gateway", BRIDGE_TIMEOUT_S))
                trigger.start()
                try:
                    _reconnect_cycle(page, trigger)
                finally:
                    trigger.join()
                assert page.is_same_document(), "the page was reloaded after the gateway restart"
