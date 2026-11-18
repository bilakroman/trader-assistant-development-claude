| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | PASS | 161.3 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 6.0 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 10.9 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 493.4 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 39.1 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | FAIL | 60.1 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 71.5 s | stop the run, start another |
| AC-I2-08 | PASS | 103.8 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 767.4 s | make down && make up with an active run |
| AC-I2-10 | FAIL | 46.3 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 105.3 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 76.4 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | PASS | 18.3 s | every observed payload validates |
| AC-I2-14 | PASS | 130.0 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 60.1 s | limits and memory after 10 minutes |
| AC-I2-17 | PASS | 472.8 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | FAIL | 195.5 s | administrator access |
| AC-I2-20 | PASS | 162.5 s | markers across timeframes |
| AC-I2-21 | PASS | 338.1 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.4 s | invalid run start requests |
| NC-I2-03 | PASS | 0.1 s | stop of an unknown run |
| NC-I2-04 | PASS | 82.8 s | run process killed |
| NC-I2-05 | PASS | 162.6 s | outcomes worker stopped |
| NC-I2-06 | PASS | 9.5 s | malformed command |
| NC-I2-07 | PASS | 352.1 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.0 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 5.6 s | (I1) open the page |
| AC-I1-03 | PASS | 17.8 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.5 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.2 s | (I1) every payload validates |
| AC-I1-11 | PASS | 448.7 s | (I1) restart with other generator settings |
| total | FAIL | 4399.3 s | AC-I2-16, 18: not run |

AC-I2-06 FAIL:
    5", f"the run's timeframe is {run['timeframe']} (D-047)"
                assert page.state().start_disabled
                closed_before_running = len(
                    [
                        f
                        for f in collector.frames("candle")
                        if f.message["payload"]["is_closed"] and f.received_at < running_seen - 1.0
                    ]
                )
                deadline = time.monotonic() + M5_CANDLES_OBSERVED * M1_PER_M5 * interval_s + EVENT_WAIT_S
                stored = Poller(1.0).until(
                    lambda: (

AC-I2-10 FAIL:
       _equals_rest_and_events(page, api, runs, run_id, finished[0], settings.candle_interval_s)
    
    checks/test_i2_chart.py:252: 
    _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
    
    page = <acceptance.browser.ChartPage object at 0x7f097b1537a0>
    api = <acceptance.rest.GatewayApi object at 0x7f097b413a70>
    runs = <acceptance.runs.RunApi object at 0x7f097b150830>
    run_id = '1616d18b-1c3a-4ad6-b610-05449ea62f77', since = 20541.694234771
    interval_s = 2.0
    
        def _equals_rest_and_events(

AC-I2-19 FAIL:
    ka_pw = secret_files.read("kafka_admin_password")
            assert _lists_topics(_kafka_admin(settings.kafka_bootstrap, "admin", kafka_pw)), (
                "admin cannot list topics through 9094"
            )
            assert not _lists_topics(_kafka_admin(settings.kafka_bootstrap, "admin", wrong)), (
                "Kafka accepted a wrong password"
            )
            assert not _lists_topics(_kafka_admin(settings.kafka_bootstrap, None, None)), (
                "Kafka accepted no credentials"
            )
            postgres = host_facts.text("admin-postgres.txt")
            assert "market_data" in postgres and "strategy_outcomes" in postgres, (
