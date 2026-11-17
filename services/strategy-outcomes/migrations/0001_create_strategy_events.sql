CREATE TABLE strategy_events (
    event_id     uuid        NOT NULL,
    run_id       uuid        NOT NULL,
    strategy_id  text        NOT NULL,
    sequence     bigint      NOT NULL CHECK (sequence >= 1),
    event_time   timestamptz NOT NULL,
    type         text        NOT NULL CHECK (type IN ('BUY', 'SELL', 'MARKER', 'MESSAGE')),
    content_text text        NOT NULL,
    details      jsonb,
    stored_at    timestamptz NOT NULL,
    CONSTRAINT strategy_events_pkey PRIMARY KEY (event_id),
    CONSTRAINT strategy_events_run_sequence_key UNIQUE (run_id, sequence)
);
