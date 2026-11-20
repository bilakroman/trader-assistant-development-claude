# Commands, iteration 2

Run commands and executor statuses travel over RabbitMQ between
`strategy-management` and `strategy-execution`. Values are UTF-8 JSON,
`content_type` `application/json`, persistent delivery mode. Not PHP or Python
native serialization: the message body is exactly the schema object.

## Topology

Declared by the deployment (the `rabbitmq-init` step) in virtual host
`trader`. Services do not declare or delete exchanges and queues.

| Exchange | Type | Routing key | Queue | Producer | Consumer | Schema |
| --- | --- | --- | --- | --- | --- | --- |
| `run.commands` | direct | `strategy-execution` | `strategy-execution.commands` | `strategy-management` | `strategy-execution` | `run-command.schema.json` |
| `run.status` | direct | `strategy-management` | `strategy-management.status` | `strategy-execution` | `strategy-management` | `run-status.schema.json` |
| `run.dead-letter` | fanout | - | `run.dead-letter` | broker | none (inspected by people) | any |

Both work queues are durable, quorum queues are not required, and have
`x-dead-letter-exchange: run.dead-letter`.

## Accounts and access

| Account | Configure | Write | Read |
| --- | --- | --- | --- |
| `strategy-management` | none | `run.commands` | `strategy-management.status` |
| `strategy-execution` | none | `run.status` | `strategy-execution.commands` |
| `admin` (used by `rabbitmq-init` and the administrator, tag `administrator`) | all | all | all |

Passwords are secrets (files). The default `guest` account is removed.

## Commands: `strategy-management` -> `strategy-execution`

| Command | Sent when | Executor behaviour | Answer |
| --- | --- | --- | --- |
| `run.start` | A run was created (state `starting`) | Starts one OS process for the run, which subscribes to `market.candles.v1` for the run's key | `run.status` `running` once the process consumes; `failed` with reason `start_rejected` if it cannot start (unknown strategy, capacity reached, a timeframe of the strategy that `market-data` does not serve, or an instrument or timeframe that differs from what the strategy declares) |
| `run.stop` | A stop was requested (state `stopping`) | Stops the run process gracefully | `run.status` `stopped`, reason `user_request` |

Idempotency, by `command_id` and by run:

- A `command_id` already handled is answered again with the current status of
  the run and has no other effect.
- `run.start` for a run whose process already runs is answered `running`.
- `run.stop` for a run the executor does not hold is answered `stopped`.
- A `run.status` `stopped` or `failed` without a reason is applied to the run; no reason is stored
  (CR-T-I2-04-1).
- A `run.status` for a run unknown to `strategy-management` is logged and acknowledged; it changes
  nothing (CR-T-I2-04-1).

Capacity in iteration 2 is one live run. `strategy-management` never sends a
second `run.start` while a run is active; the executor's capacity check is a
safety net.

## Statuses: `strategy-execution` -> `strategy-management`

| Message | When |
| --- | --- |
| `run.status` `running` | The run process subscribed and consumes candles |
| `run.status` `stopped`, reason `user_request` | A stop command completed |
| `run.status` `stopped`, reason `shutdown` | The executor received SIGTERM and stopped its runs gracefully |
| `run.status` `failed`, reason `process_exited` | A run process ended without a stop command |
| `run.status` `failed`, reason `data_rewound` | The run received a candle of one of its keys that is earlier than the previous one: the replay started again while the run was active (from contract set 1.2.0) |
| `run.status` `failed`, reason `start_rejected` | A start command could not be carried out |
| `executor.started` | A new executor process started; it holds no runs |

## Run life cycle in `strategy-management`

```
            start request            run.status running
  (none) ---------------> starting -------------------> running
                            |  \                           |
         start timeout 60 s |   \ stop request             | stop request
         or start_rejected  |    \                         v
                            v     `-------------------> stopping --run.status stopped--> stopped
                          failed <--run.status failed-- (any active state)
```

| Event | From | To | `state_reason` |
| --- | --- | --- | --- |
| Start request | - | `starting` | - |
| `run.status` `running` | `starting` | `running` | - |
| Stop request | `starting`, `running` | `stopping` | - |
| `run.status` `stopped` | `stopping`, `running`, `starting` | `stopped` | reason from the status |
| `run.status` `failed` | any active | `failed` | reason from the status |
| No `running` within `RUN_START_TIMEOUT_SECONDS` (60) | `starting` | `failed` | `start_timeout`; a `run.stop` is also sent |
| `executor.started` | any active | `stopped` | `executor_restarted` |

Rules:

1. Active states are `starting`, `running`, `stopping`. At most one run is
   active; the database enforces it (a partial unique index or equivalent).
2. Every state change increments `state_version`, and is written in one
   database transaction together with its outgoing messages: the command for
   the executor (if any) and the `run.state_changed` message for
   `strategy.runs.v1`. A worker delivers them from this outbox in commit order,
   with publisher confirms, and marks them sent only after the broker
   confirmed. Delivery is at-least-once.
3. A status that does not fit the current state (for example `running` for a
   stopped run) is logged at warning level and ignored; it does not change the
   state. If it is `running` for a terminal run, a `run.stop` is sent so that
   no orphan process remains.
4. A `stopping` run whose executor never answers stays `stopping` until the
   executor announces `executor.started`. The stop request may be repeated; it
   resends `run.stop`.
5. A full restart of the system therefore ends with every former active run
   `stopped` with reason `executor_restarted` (or `shutdown`, if the executor
   reported it before stopping). Runs are never resumed automatically.

## Delivery and failures

- Consumers acknowledge a message only after it is fully processed (state
  committed, process started or stopped).
- A message that fails schema validation, or a command for an unknown strategy
  that cannot be answered, is rejected without requeue and lands in
  `run.dead-letter`; it is logged at error level with its `message_id` or
  `command_id`. It must not stop the consumer.
- A processing error that may succeed later (database unavailable) is requeued
  after a delay of at least 1 s; after 5 attempts the message is dead-lettered.
