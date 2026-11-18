# T-I2-11-logging Info-level logging rule D-050
Status: PARTIAL (the live Loki check has not run yet, see Not done)
Base commit: 4578bac (merged origin/integration/i2 19dc02b)   Head commit: see the PR

## What was done
Field names: `method`, `path_template`, `status`, `duration_seconds` (`duration_ms` in market-data, unchanged), `correlation_id`.
Health and metrics requests are logged at debug (web: not logged).
- strategy-management: `request served` (RequestLifecycleSubscriber, info; operational routes debug); `run state changed` (RunOutbox, covers start, stop, applied status, expiry, executor restart; fields run_id, state, previous_state, state_version); `executor message received` (ConsumeExecutorStatuses; message_id, type); `outbox message delivered` raised from debug to info (RelayOutbox; destination, message_id).
- strategy-outcomes: `request served` (same subscriber); `strategy event stored` and `strategy event already stored, delivery ignored` (ConsumeStrategyEvents; event_id, run_id, sequence, event_type).
- market-data: the existing request line now says `request served`, logs `path_template` (mux pattern, `unmatched` for unknown paths) instead of the raw path.
- strategy-execution: `command received` (CommandConsumer; command_id, run_id, command_type); `run status sent` (AmqpStatusReporter; run_id, state, reason, never the detail); JSON formatter fields `command_type`, `state`, `reason` added. Existing `event published`, `run launched` kept.
- gateway: new HttpRequestLogMiddleware, `request served` for every route incl. session and candles (info; /health/*, /metrics debug). Existing forwarding, websocket and audit lines kept.
- web: nginx access log now `request served` with method, path_template (`/api/`, `/ws`, `static`; nginx has no route templates), status, duration_seconds, bytes, correlation_id. Health locations stay `access_log off`; web has no /metrics location.

## Verification
- make lint-strategy-management / test-strategy-management: pass; 276 tests
- make lint-strategy-outcomes / test-strategy-outcomes: pass; 185 tests
- make lint-market-data / test-market-data: pass
- make lint-strategy-execution / test-strategy-execution: pass; 155 passed
- make lint-gateway / test-gateway: pass; 236 tests
- make lint-web / test-web: pass; `nginx -t` on the new config: ok
- make up, activity, Loki, compose-check, down: not run yet (lock busy)

## Deviations and substitutions
Gateway does not log each consumed Kafka candle/run message (high volume; not named by the lead). web has no per-template route and no run state or event lines (static server).

## Not done
Locked stack verification and Loki result per container; script at /tmp/claude-1000/scratch/verify.sh is queued on the host lock.

## Change requests
none
