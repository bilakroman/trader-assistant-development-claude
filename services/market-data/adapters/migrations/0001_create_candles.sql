-- One row per candle identity, holding its latest version; the upsert keeps the higher sequence.
CREATE TABLE candles (
    instrument text        NOT NULL,
    timeframe  text        NOT NULL,
    open_time  timestamptz NOT NULL,
    open       numeric(12, 5) NOT NULL,
    high       numeric(12, 5) NOT NULL,
    low        numeric(12, 5) NOT NULL,
    close      numeric(12, 5) NOT NULL,
    is_closed  boolean     NOT NULL,
    source     text        NOT NULL,
    sequence   bigint      NOT NULL CHECK (sequence >= 1),
    PRIMARY KEY (instrument, timeframe, open_time)
);
