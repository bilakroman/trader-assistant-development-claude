package adapters

import (
	"context"
	"errors"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const (
	maxConnections = 4
	batchChunkSize = 500

	upsertStatement = `
INSERT INTO candles (instrument, timeframe, open_time, open, high, low, close, is_closed, source, sequence, volume)
VALUES ($1, $2, $3, $4::numeric, $5::numeric, $6::numeric, $7::numeric, $8, $9, $10, $11::numeric)
ON CONFLICT (source, instrument, timeframe, open_time) DO UPDATE
SET open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low, close = EXCLUDED.close,
    is_closed = EXCLUDED.is_closed, sequence = EXCLUDED.sequence, volume = EXCLUDED.volume
WHERE candles.sequence < EXCLUDED.sequence`

	// The sequence of the stream is recorded in the same statement, so a stored candle and the highest assigned
	// sequence never disagree (streams.md rule 2). Data-modifying CTEs run whether or not they are referenced.
	saveStatement = `
WITH saved AS (` + upsertStatement + `)
INSERT INTO stream_sequences (instrument, timeframe, sequence) VALUES ($1, $2, $10)
ON CONFLICT (instrument, timeframe) DO UPDATE SET sequence = GREATEST(stream_sequences.sequence, EXCLUDED.sequence)`

	recordSequenceStatement = `
INSERT INTO stream_sequences (instrument, timeframe, sequence) VALUES ($1, $2, $3)
ON CONFLICT (instrument, timeframe) DO UPDATE SET sequence = GREATEST(stream_sequences.sequence, EXCLUDED.sequence)`

	candleColumns = `instrument, timeframe, open_time, open::text, high::text, low::text, close::text, is_closed, source, sequence, volume::text`

	// The inner query takes the most recent rows, the outer one puts them in ascending order.
	selectStatement = `
SELECT ` + candleColumns + `
FROM (
    SELECT * FROM candles
    WHERE source = $1 AND instrument = $2 AND timeframe = $3
      AND ($4::timestamptz IS NULL OR open_time >= $4)
      AND ($5::timestamptz IS NULL OR open_time < $5)
    ORDER BY open_time DESC
    LIMIT $6
) AS recent
ORDER BY open_time ASC`

	followingStatement = `
SELECT ` + candleColumns + `
FROM candles
WHERE source = $1 AND instrument = $2 AND timeframe = $3 AND open_time >= $4
ORDER BY open_time ASC
LIMIT $5`

	eraseStatement = `DELETE FROM candles WHERE source = $1 AND instrument = $2`

	maxSequenceStatement = `SELECT COALESCE(max(sequence), 0) FROM stream_sequences WHERE instrument = $1 AND timeframe = $2`

	latestClosedStatement = `SELECT max(open_time) FROM candles WHERE source = $1 AND instrument = $2 AND timeframe = $3 AND is_closed`
)

// PostgresCandleStore keeps the latest version of each candle in PostgreSQL. It reads and erases the candles of its
// active source only: the generator and histdata periods overlap in time and are never mixed in one stream.
type PostgresCandleStore struct {
	pool   *pgxpool.Pool
	source domain.Source
}

// NewPostgresCandleStore opens a lazily connecting pool; the first query connects.
func NewPostgresCandleStore(ctx context.Context, settings PostgresSettings, source domain.Source) (*PostgresCandleStore, error) {
	config, err := pgxpool.ParseConfig("sslmode=disable")
	if err != nil {
		return nil, fmt.Errorf("postgres config: %w", err)
	}
	config.MaxConns = maxConnections
	config.ConnConfig.Host = settings.host
	config.ConnConfig.Port = PostgresPort
	config.ConnConfig.Database = settings.database
	config.ConnConfig.User = settings.user
	config.ConnConfig.Password = settings.password
	if settings.schema != "" {
		config.ConnConfig.RuntimeParams["search_path"] = settings.schema
	}
	pool, err := pgxpool.NewWithConfig(ctx, config)
	if err != nil {
		return nil, fmt.Errorf("create postgres pool: %w", err)
	}
	return &PostgresCandleStore{pool: pool, source: source}, nil
}

// Close releases the connections.
func (s *PostgresCandleStore) Close() {
	s.pool.Close()
}

// Ping checks that the database answers.
func (s *PostgresCandleStore) Ping(ctx context.Context) error {
	if err := s.pool.Ping(ctx); err != nil {
		return fmt.Errorf("ping postgres: %w", err)
	}
	return nil
}

// Save stores a version and records its sequence; a stored version with an equal or higher sequence stays.
func (s *PostgresCandleStore) Save(ctx context.Context, candle domain.Candle) error {
	if _, err := s.pool.Exec(ctx, saveStatement, upsertArguments(candle)...); err != nil {
		return fmt.Errorf("save candle: %w", err)
	}
	return nil
}

// SaveAll stores many versions, all or none. A small batch is one round trip in the implicit transaction of the
// batch; a long one (the generated history) is sent in an explicit transaction, in chunks.
func (s *PostgresCandleStore) SaveAll(ctx context.Context, candles []domain.Candle) (err error) {
	if len(candles) <= batchChunkSize {
		return s.saveBatch(ctx, candles)
	}
	transaction, err := s.pool.Begin(ctx)
	if err != nil {
		return fmt.Errorf("begin transaction: %w", err)
	}
	defer func() {
		if err != nil {
			// The original error is the one to report; a failed rollback only means the connection is gone.
			_ = transaction.Rollback(context.WithoutCancel(ctx))
		}
	}()
	for start := 0; start < len(candles); start += batchChunkSize {
		chunk := candles[start:min(start+batchChunkSize, len(candles))]
		if err = transaction.SendBatch(ctx, upsertBatch(chunk)).Close(); err != nil {
			return fmt.Errorf("save candle batch: %w", err)
		}
	}
	if err = s.recordSequences(ctx, transaction, candles); err != nil {
		return err
	}
	if err = transaction.Commit(ctx); err != nil {
		return fmt.Errorf("commit candles: %w", err)
	}
	return nil
}

// saveBatch sends the upserts and the sequence records of a small batch in one round trip.
func (s *PostgresCandleStore) saveBatch(ctx context.Context, candles []domain.Candle) error {
	batch := upsertBatch(candles)
	queueSequences(batch, candles)
	if err := s.pool.SendBatch(ctx, batch).Close(); err != nil {
		return fmt.Errorf("save candle batch: %w", err)
	}
	return nil
}

func (s *PostgresCandleStore) recordSequences(ctx context.Context, transaction pgx.Tx, candles []domain.Candle) error {
	batch := &pgx.Batch{}
	queueSequences(batch, candles)
	if err := transaction.SendBatch(ctx, batch).Close(); err != nil {
		return fmt.Errorf("record sequences: %w", err)
	}
	return nil
}

func upsertBatch(candles []domain.Candle) *pgx.Batch {
	batch := &pgx.Batch{}
	for _, candle := range candles {
		batch.Queue(upsertStatement, upsertArguments(candle)...)
	}
	return batch
}

// queueSequences records the highest sequence of every stream among the candles.
func queueSequences(batch *pgx.Batch, candles []domain.Candle) {
	highest := make(map[domain.StreamKey]uint64)
	for _, candle := range candles {
		key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
		highest[key] = max(highest[key], candle.Sequence())
	}
	for key, sequence := range highest {
		batch.Queue(recordSequenceStatement, key.Instrument().String(), key.Timeframe().String(), int64(sequence))
	}
}

// Query returns the most recent matching candles, oldest first.
func (s *PostgresCandleStore) Query(ctx context.Context, query application.CandleQuery) ([]domain.Candle, error) {
	from, to := optionalTime(query.From), optionalTime(query.To)
	rows, err := s.pool.Query(ctx, selectStatement,
		string(s.source), query.Key().Instrument().String(), query.Key().Timeframe().String(), from, to, query.Limit())
	if err != nil {
		return nil, fmt.Errorf("select candles: %w", err)
	}
	return collectCandles(rows, query.Limit())
}

// Following returns the oldest candles of the stream that open at or after from.
func (s *PostgresCandleStore) Following(ctx context.Context, key domain.StreamKey, from time.Time, limit int) ([]domain.Candle, error) {
	rows, err := s.pool.Query(ctx, followingStatement, string(s.source), key.Instrument().String(), key.Timeframe().String(), from, limit)
	if err != nil {
		return nil, fmt.Errorf("select following candles: %w", err)
	}
	return collectCandles(rows, limit)
}

// EraseInstrument deletes every candle of the instrument and the active source; stream_sequences stays.
func (s *PostgresCandleStore) EraseInstrument(ctx context.Context, instrument domain.Instrument) error {
	if _, err := s.pool.Exec(ctx, eraseStatement, string(s.source), instrument.String()); err != nil {
		return fmt.Errorf("erase candles: %w", err)
	}
	return nil
}

func collectCandles(rows pgx.Rows, capacity int) ([]domain.Candle, error) {
	defer rows.Close()
	candles := make([]domain.Candle, 0, min(capacity, batchChunkSize))
	for rows.Next() {
		candle, err := scanCandle(rows)
		if err != nil {
			return nil, err
		}
		candles = append(candles, candle)
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("read candles: %w", err)
	}
	return candles, nil
}

// MaxSequence returns the highest sequence ever assigned in the stream, by any source.
func (s *PostgresCandleStore) MaxSequence(ctx context.Context, key domain.StreamKey) (uint64, error) {
	var highest int64
	if err := s.pool.QueryRow(ctx, maxSequenceStatement, key.Instrument().String(), key.Timeframe().String()).Scan(&highest); err != nil {
		return 0, fmt.Errorf("read highest sequence: %w", err)
	}
	return uint64(highest), nil
}

// LatestClosedOpenTime returns the open time of the newest closed candle of the stream.
func (s *PostgresCandleStore) LatestClosedOpenTime(ctx context.Context, key domain.StreamKey) (time.Time, bool, error) {
	var latest *time.Time
	if err := s.pool.QueryRow(ctx, latestClosedStatement, string(s.source), key.Instrument().String(), key.Timeframe().String()).Scan(&latest); err != nil {
		return time.Time{}, false, fmt.Errorf("read latest closed candle: %w", err)
	}
	if latest == nil {
		return time.Time{}, false, nil
	}
	return latest.UTC(), true, nil
}

func upsertArguments(candle domain.Candle) []any {
	var volume *string
	if candle.Volume().IsPresent() {
		text := candle.Volume().String()
		volume = &text
	}
	return []any{
		candle.Instrument().String(), candle.Timeframe().String(), candle.OpenTime(),
		candle.Open().String(), candle.High().String(), candle.Low().String(), candle.Close().String(),
		candle.IsClosed(), string(candle.Source()), int64(candle.Sequence()), volume,
	}
}

func optionalTime(bound func() (time.Time, bool)) *time.Time {
	value, present := bound()
	if !present {
		return nil
	}
	return &value
}

func scanCandle(rows pgx.Rows) (domain.Candle, error) {
	var (
		instrument, timeframe, source string
		openTime                      time.Time
		prices                        [4]string
		closed                        bool
		sequence                      int64
		volume                        *string
	)
	if err := rows.Scan(&instrument, &timeframe, &openTime, &prices[0], &prices[1], &prices[2], &prices[3], &closed, &source, &sequence, &volume); err != nil {
		return domain.Candle{}, fmt.Errorf("scan candle: %w", err)
	}
	candle, err := rebuildCandle(instrument, timeframe, source, openTime, prices, closed, sequence, volume)
	if err != nil {
		return domain.Candle{}, fmt.Errorf("stored candle is invalid: %w", err)
	}
	return candle, nil
}

func rebuildCandle(instrumentCode, timeframeCode, source string, openTime time.Time, prices [4]string, closed bool, sequence int64, volumeText *string) (domain.Candle, error) {
	instrument, err := domain.NewInstrument(instrumentCode)
	if err != nil {
		return domain.Candle{}, err
	}
	timeframe, err := domain.NewTimeframe(timeframeCode)
	if err != nil {
		return domain.Candle{}, err
	}
	var parsed [4]domain.Price
	for position, text := range prices {
		if parsed[position], err = domain.ParsePrice(text); err != nil {
			return domain.Candle{}, err
		}
	}
	volume := domain.NoVolume()
	if volumeText != nil {
		if volume, err = domain.ParseVolume(*volumeText); err != nil {
			return domain.Candle{}, err
		}
	}
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: timeframe, OpenTime: openTime,
		Open: parsed[0], High: parsed[1], Low: parsed[2], Close: parsed[3],
		Closed: closed, Source: domain.Source(source), Volume: volume,
	})
	if err != nil {
		return domain.Candle{}, err
	}
	if sequence < 1 {
		return domain.Candle{}, errors.New("sequence must be at least 1")
	}
	return candle.WithSequence(uint64(sequence))
}
