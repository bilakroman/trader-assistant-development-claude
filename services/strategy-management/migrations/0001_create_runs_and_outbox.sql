CREATE TABLE runs (
    run_id        uuid PRIMARY KEY,
    created_order bigint GENERATED ALWAYS AS IDENTITY,
    strategy_id   text        NOT NULL,
    instrument    text        NOT NULL,
    timeframe     text        NOT NULL,
    mode          text        NOT NULL,
    state         text        NOT NULL CHECK (state IN ('starting', 'running', 'stopping', 'stopped', 'failed')),
    state_reason  text,
    state_version integer     NOT NULL CHECK (state_version >= 1),
    created_at    timestamptz NOT NULL,
    started_at    timestamptz,
    stopped_at    timestamptz,
    updated_at    timestamptz NOT NULL
);

-- At most one active run: every active row has the same index key, so a second one is refused.
CREATE UNIQUE INDEX runs_one_active ON runs ((1)) WHERE state IN ('starting', 'running', 'stopping');

CREATE INDEX runs_starting_created_at ON runs (created_at) WHERE state = 'starting';

CREATE UNIQUE INDEX runs_created_order ON runs (created_order);

-- Outgoing messages, written in the transaction of the state change that causes them. `sequence` is the commit
-- order: all writing transactions are serialised by an advisory lock, so it is assigned in commit order.
CREATE TABLE outbox (
    sequence    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    destination text        NOT NULL CHECK (destination IN ('executor_commands', 'run_states')),
    message_key text        NOT NULL,
    message_id  uuid        NOT NULL,
    body        text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    sent_at     timestamptz
);

CREATE INDEX outbox_pending ON outbox (sequence) WHERE sent_at IS NULL;
