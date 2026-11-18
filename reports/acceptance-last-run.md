| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | PASS | 103.8 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 4.1 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 4.3 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 292.4 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 33.5 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | PASS | 53.8 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 59.7 s | stop the run, start another |
| AC-I2-08 | PASS | 101.1 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 309.4 s | make down && make up with an active run |
| AC-I2-10 | PASS | 86.8 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 41.2 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 51.6 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | FAIL | 11.5 s | every observed payload validates |
| AC-I2-14 | PASS | 71.7 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 40.0 s | limits and memory after 10 minutes |
| AC-I2-17 | PASS | 126.8 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | FAIL | 74.1 s | administrator access |
| AC-I2-20 | PASS | 157.8 s | markers across timeframes |
| AC-I2-21 | PASS | 107.5 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.3 s | invalid run start requests |
| NC-I2-03 | PASS | 0.1 s | stop of an unknown run |
| NC-I2-04 | PASS | 55.8 s | run process killed |
| NC-I2-05 | PASS | 77.8 s | outcomes worker stopped |
| NC-I2-06 | PASS | 3.7 s | malformed command |
| NC-I2-07 | PASS | 132.2 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.0 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 2.2 s | (I1) open the page |
| AC-I1-03 | PASS | 14.4 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.3 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.1 s | (I1) every payload validates |
| AC-I1-11 | PASS | 109.7 s | (I1) restart with other generator settings |
| total | FAIL | 2127.9 s | AC-I2-16, 18: not run |

AC-I2-13 FAIL:
    host_facts = <acceptance.hostfacts.HostFacts object at 0x7f6e67e122a0>
    ledger = <acceptance.contracts.ValidationLedger object at 0x7f6e67e12b10>
    observations = <acceptance.observations.ObservationStore object at 0x7f6e67e12330>
    
        def test_AC_I2_13(host_facts: HostFacts, ledger: ValidationLedger, observations: ObservationStore) -> None:
            """Everything observed validated; validate.py exits 0 with the iteration 1 examples."""
            contracts = host_facts.operation("contracts")
            assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    >       drained = observations.read(RABBIT_DRAINED_FILE)
                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    
    checks/test_i2_infra.py:218: 

AC-I2-19 FAIL:
    bject at 0x7f6a1d10a7e0>
    wrong = 'wrong-password-2Unv'
    
        def _check_kafka_ui(settings: Settings, secret_files: SecretFiles, wrong: str) -> None:
            base = "http://127.0.0.1:8081"
            assert host_facts_available(base), "Kafka UI does not answer on 127.0.0.1:8081"
            anonymous = httpx.get(f"{base}/api/clusters", follow_redirects=False, timeout=10)
            assert anonymous.status_code in (301, 302, 303, 307, 401) and "login" in (
                anonymous.headers.get("location", "login")
            ), anonymous
            password = secret_files.read("kafka_ui_admin_password")
            ok = httpx.post(
