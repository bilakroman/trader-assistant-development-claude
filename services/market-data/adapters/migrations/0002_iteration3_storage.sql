-- Iteration 3 (docs/design-i3.md, "Storage"). Existing rows of `candles` are kept.

-- Minute candles imported from CSV files; written only by the import command, read by the replay and the internal API.
CREATE TABLE imported_candles (
    instrument text           NOT NULL,
    open_time  timestamptz    NOT NULL,
    open       numeric(12, 5) NOT NULL,
    high       numeric(12, 5) NOT NULL,
    low        numeric(12, 5) NOT NULL,
    close      numeric(12, 5) NOT NULL,
    PRIMARY KEY (instrument, open_time)
);

-- One row per imported file; an unchanged file (same size and sha256) is skipped by the next import.
CREATE TABLE import_files (
    file_name   text        PRIMARY KEY,
    size_bytes  bigint      NOT NULL,
    sha256      text        NOT NULL,
    rows        bigint      NOT NULL,
    first_time  timestamptz NOT NULL,
    last_time   timestamptz NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);

-- The generator and histdata periods overlap in time, so the source joins the key; the volume is optional.
ALTER TABLE candles ADD COLUMN volume numeric(20, 8);
ALTER TABLE candles DROP CONSTRAINT candles_pkey;
ALTER TABLE candles ADD PRIMARY KEY (source, instrument, timeframe, open_time);

-- Last sequence assigned per stream, shared by all sources and kept when a replay is erased (streams.md rules 2 and 9).
CREATE TABLE stream_sequences (
    instrument text   NOT NULL,
    timeframe  text   NOT NULL,
    sequence   bigint NOT NULL CHECK (sequence >= 1),
    PRIMARY KEY (instrument, timeframe)
);

INSERT INTO stream_sequences (instrument, timeframe, sequence)
SELECT instrument, timeframe, max(sequence) FROM candles GROUP BY instrument, timeframe;
