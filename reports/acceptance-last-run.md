| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | PASS | 110.1 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 3.3 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 4.1 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 482.3 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 33.3 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | PASS | 63.2 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 59.9 s | stop the run, start another |
| AC-I2-08 | PASS | 100.9 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 488.5 s | make down && make up with an active run |
| AC-I2-10 | PASS | 168.3 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 66.0 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 59.4 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | FAIL | 11.5 s | every observed payload validates |
| AC-I2-14 | PASS | 73.2 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 47.1 s | limits and memory after 10 minutes |
| AC-I2-17 | PASS | 247.8 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | PASS | 139.1 s | administrator access |
| AC-I2-20 | PASS | 157.0 s | markers across timeframes |
| AC-I2-21 | PASS | 150.4 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.3 s | invalid run start requests |
| NC-I2-03 | PASS | 0.2 s | stop of an unknown run |
| NC-I2-04 | PASS | 59.5 s | run process killed |
| NC-I2-05 | PASS | 92.1 s | outcomes worker stopped |
| NC-I2-06 | PASS | 6.4 s | malformed command |
| NC-I2-07 | PASS | 293.6 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.0 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 2.4 s | (I1) open the page |
| AC-I1-03 | PASS | 14.6 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.6 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.2 s | (I1) every payload validates |
| AC-I1-11 | PASS | 230.1 s | (I1) restart with other generator settings |
| total | FAIL | 3165.6 s | AC-I2-16, 18: not run |

AC-I2-13 FAIL:
    host_facts = <acceptance.hostfacts.HostFacts object at 0x7f9fa50b3710>
    ledger = <acceptance.contracts.ValidationLedger object at 0x7f9fa50b2240>
    observations = <acceptance.observations.ObservationStore object at 0x7f9fa50b2060>
    
        def test_AC_I2_13(host_facts: HostFacts, ledger: ValidationLedger, observations: ObservationStore) -> None:
            """Everything observed validated; validate.py exits 0 with the iteration 1 examples."""
            contracts = host_facts.operation("contracts")
            assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
            drained = observations.read(RABBIT_DRAINED_FILE)
    >       assert not drained["invalid"], f"invalid RabbitMQ messages: {drained['invalid'][:3]}"
    E       AssertionError: invalid RabbitMQ messages: ['rabbitmq:run.commands: Expecting value: line 1 column 1 (char 0)']
    E       assert not ['rabbitmq:run.commands: Expecting value: line 1 column 1 (char 0)']
