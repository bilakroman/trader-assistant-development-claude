| ID | Result | Duration | Check |
| --- | --- | --- | --- |
| AC-I2-01 | FAIL | 192.8 s | clean start, 16 healthy containers, start order |
| AC-I2-02 | PASS | 5.2 s | no session: only the login form, 401 everywhere |
| AC-I2-03 | PASS | 8.7 s | login, cookie flags, wrong password, audit line |
| AC-I2-04 | PASS | 368.3 s | idle timeout 60 s, expiry and logout |
| AC-I2-05 | PASS | 38.6 s | timeframes M1, M5, M15 and aggregation |
| AC-I2-06 | PASS | 60.8 s | start the run: M5 events and markers, second start 409 |
| AC-I2-07 | PASS | 70.1 s | stop the run, start another |
| AC-I2-08 | PASS | 108.6 s | reload with an active and a stopped run |
| AC-I2-09 | PASS | 493.1 s | make down && make up with an active run |
| AC-I2-10 | PASS | 190.8 s | gateway restart and buffer overflow |
| AC-I2-11 | PASS | 70.0 s | market-data stopped for 4 x T |
| AC-I2-12 | PASS | 59.4 s | Grafana, Prometheus, Loki, correlation id |
| AC-I2-13 | FAIL | 14.2 s | every observed payload validates |
| AC-I2-14 | FAIL | 122.9 s | ports, UIDs, secrets, isolation, audit |
| AC-I2-15 | PASS | 47.2 s | limits and memory after 10 minutes |
| AC-I2-17 | FAIL | 271.4 s | iteration 1 checks AC-I1-02, 03, 06, 07, 11 |
| AC-I2-19 | FAIL | 60.2 s | administrator access |
| AC-I2-20 | PASS | 163.0 s | markers across timeframes |
| AC-I2-21 | FAIL | 165.4 s | interface additions |
| NC-I2-01 | PASS | 0.1 s | candles of an unserved instrument |
| NC-I2-02 | PASS | 0.5 s | invalid run start requests |
| NC-I2-03 | PASS | 0.1 s | stop of an unknown run |
| NC-I2-04 | PASS | 67.7 s | run process killed |
| NC-I2-05 | PASS | 92.1 s | outcomes worker stopped |
| NC-I2-06 | PASS | 6.6 s | malformed command |
| NC-I2-07 | FAIL | 327.7 s | rabbitmq stopped during start |
| NC-I2-08 | PASS | 0.1 s | invalid WebSocket frame |
| AC-I1-02 | PASS | 4.9 s | (I1) open the page |
| AC-I1-03 | PASS | 17.7 s | (I1) watch the page for 6 x T |
| AC-I1-06 | PASS | 0.6 s | (I1) make down && make up, same candles |
| AC-I1-07 | PASS | 0.1 s | (I1) every payload validates |
| AC-I1-11 | FAIL | 248.1 s | (I1) restart with other generator settings |
| total | FAIL | 3277.0 s | AC-I2-16, 18: not run |

AC-I2-01 FAIL:
    host_facts = <acceptance.hostfacts.HostFacts object at 0x7f23e1bc3b30>
    
        def test_AC_I2_01(host_facts: HostFacts) -> None:
            """Clean start within 300 s: 16 containers healthy, both init containers exited 0, start order kept."""
            assert host_facts.operation("clean").exit_code == 0, "make clean failed"
            up = host_facts.operation("up")
            assert up.exit_code == 0, f"make up exited with {up.exit_code}"
            assert up.seconds <= UP_TIMEOUT_S, f"make up took {up.seconds:.0f} s"
            states = {entry["Service"]: entry for entry in host_facts.json_lines("up-ps.json")}
            for service in LONG_RUNNING:
                assert service in states, f"{service} is missing: {sorted(states)}"
                assert states[service]["State"] == "running" and states[service]["Health"] == "healthy", states[

AC-I2-13 FAIL:
    host_facts = <acceptance.hostfacts.HostFacts object at 0x7fa788f569c0>
    ledger = <acceptance.contracts.ValidationLedger object at 0x7fa788f54560>
    observations = <acceptance.observations.ObservationStore object at 0x7fa788f56cf0>
    
        def test_AC_I2_13(host_facts: HostFacts, ledger: ValidationLedger, observations: ObservationStore) -> None:
            """Everything observed validated; validate.py exits 0 with the iteration 1 examples."""
            contracts = host_facts.operation("contracts")
            assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    >       drained = observations.read(RABBIT_DRAINED_FILE)
                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    
    checks/test_i2_infra.py:218: 

AC-I2-14 FAIL:
    published}"
                assert not container.mounts_docker_socket, f"{service} mounts the Docker socket"
                if container.running:
                    processes = ProcessList(host_facts.text(f"top-{service}.txt")).rows
                    assert processes, f"no process list of {service}"
                    assert all(row.uid != 0 for row in processes), f"{service} runs a root process: {processes}"
                    assert any(row.pid == container.main_process_id for row in processes), (
                        f"{service}: main process not listed"
                    )
                else:
                    assert re.match(r"^[1-9][0-9]*(:|$)", container.configured_user), (
                        f"{service}: user {container.configured_user!r}"

AC-I2-17 FAIL:
    not passed: AC-I1-11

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

AC-I2-21 FAIL:
    l(
                    lambda: [e["event_time"] for e in _marker_events(runs, run_id)] or None,
                    90.0,
                    "an event of the new run",
                )
                page.wait_for(lambda s: list(s.marker_times) == stored, 30.0, "markers to appear without a reload")
                assert page.is_same_document()
                page.traffic.verify()
                # (b) market-data paused while the WebSocket stays open.
                page.wait_for(lambda s: s.freshness == "fresh", 10.0, "fresh data")
                bridge.request("ac21-stop-market-data", BRIDGE_TIMEOUT_S)
                try:

NC-I2-07 FAIL:
    settings = Settings(web_url='http://web:8080', gateway_url='http://gateway:8080', market_data_url='http://market-data:8080', stra... rabbitmq_amqp_host='rabbitmq', account_dir=PosixPath('/run-data/account'), secrets_dir=PosixPath('/run-data/secrets'))
    validator = <acceptance.contracts.ContractValidator object at 0x7fe294ee1760>
    runs = <acceptance.runs.RunApi object at 0x7fe294cc1340>
    bridge = <acceptance.bridge.HostBridge object at 0x7fe294f02ae0>
    
        def test_NC_I2_07(settings: Settings, validator: ContractValidator, runs: RunApi, bridge: HostBridge) -> None:
            """With rabbitmq down for 5 s after the start the run reaches running or fails, never stays starting."""
            runs.ensure_stopped()
            with BrowserSession(settings.web_url, validator) as browser:
                page = _open(browser)
                previous = page.state().run_id
                page.click("run-start")

AC-I1-11 FAIL:
    i.py:67: 
    _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
    checks/test_api.py:99: in _measure_pace
        with WebSocketSession(settings.websocket_url, validator, "ws:ac11") as socket:
    acceptance/websocket.py:52: in __enter__
        connect(self._url, open_timeout=OPEN_TIMEOUT_S, additional_headers=self._headers())
    /usr/local/lib/python3.12/dist-packages/websockets/sync/client.py:816: in connect
        connection = connecter.connect()
                     ^^^^^^^^^^^^^^^^^^^
    /usr/local/lib/python3.12/dist-packages/websockets/sync/client.py:496: in connect
        connection = self.open_connection(deadline)
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
