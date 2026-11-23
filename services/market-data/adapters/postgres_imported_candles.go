package adapters

import (
	"context"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"

	"trader-assistant/market-data/domain"
)

const (
	importedBoundsStatement = `SELECT min(open_time), max(open_time) FROM imported_candles WHERE instrument = $1`

	importedFromStatement = `
SELECT open_time, open::text, high::text, low::text, close::text
FROM imported_candles
WHERE instrument = $1 AND open_time >= $2
ORDER BY open_time
LIMIT $3`

	importedBetweenStatement = `
SELECT open_time, open::text, high::text, low::text, close::text
FROM imported_candles
WHERE instrument = $1 AND open_time >= $2 AND open_time < $3
ORDER BY open_time
LIMIT $4`
)

// PostgresImportedCandles reads the M1 candles written by the import command from imported_candles.
type PostgresImportedCandles struct {
	store *PostgresCandleStore
}

// NewPostgresImportedCandles reads through the connection pool of the store.
func NewPostgresImportedCandles(store *PostgresCandleStore) *PostgresImportedCandles {
	return &PostgresImportedCandles{store: store}
}

// Bounds returns the open times of the first and the last imported candle of the instrument.
func (r *PostgresImportedCandles) Bounds(ctx context.Context, instrument domain.Instrument) (time.Time, time.Time, bool, error) {
	var first, last *time.Time
	if err := r.store.pool.QueryRow(ctx, importedBoundsStatement, instrument.String()).Scan(&first, &last); err != nil {
		return time.Time{}, time.Time{}, false, fmt.Errorf("read imported bounds: %w", err)
	}
	if first == nil || last == nil {
		return time.Time{}, time.Time{}, false, nil
	}
	return first.UTC(), last.UTC(), true, nil
}

// From returns up to limit imported candles that open at or after from, oldest first.
func (r *PostgresImportedCandles) From(ctx context.Context, instrument domain.Instrument, from time.Time, limit int) ([]domain.Candle, error) {
	rows, err := r.store.pool.Query(ctx, importedFromStatement, instrument.String(), from, limit)
	if err != nil {
		return nil, fmt.Errorf("select imported candles: %w", err)
	}
	return r.collect(rows, instrument, limit)
}

// Between returns up to limit imported candles with from <= open_time < to, oldest first.
func (r *PostgresImportedCandles) Between(ctx context.Context, instrument domain.Instrument, from, to time.Time, limit int) ([]domain.Candle, error) {
	rows, err := r.store.pool.Query(ctx, importedBetweenStatement, instrument.String(), from, to, limit)
	if err != nil {
		return nil, fmt.Errorf("select imported candles: %w", err)
	}
	return r.collect(rows, instrument, limit)
}

func (r *PostgresImportedCandles) collect(rows pgx.Rows, instrument domain.Instrument, capacity int) ([]domain.Candle, error) {
	defer rows.Close()
	m1, err := domain.NewTimeframe("M1")
	if err != nil {
		return nil, err
	}
	candles := make([]domain.Candle, 0, min(capacity, replayBatchSize))
	for rows.Next() {
		var (
			openTime time.Time
			prices   [4]string
		)
		if err := rows.Scan(&openTime, &prices[0], &prices[1], &prices[2], &prices[3]); err != nil {
			return nil, fmt.Errorf("scan imported candle: %w", err)
		}
		candle, err := r.rebuild(instrument, m1, openTime, prices)
		if err != nil {
			return nil, fmt.Errorf("imported candle is invalid: %w", err)
		}
		candles = append(candles, candle)
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("read imported candles: %w", err)
	}
	return candles, nil
}

func (r *PostgresImportedCandles) rebuild(instrument domain.Instrument, m1 domain.Timeframe, openTime time.Time, prices [4]string) (domain.Candle, error) {
	var parsed [4]domain.Price
	for position, text := range prices {
		price, err := domain.ParsePrice(text)
		if err != nil {
			return domain.Candle{}, err
		}
		parsed[position] = price
	}
	return domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: m1, OpenTime: openTime,
		Open: parsed[0], High: parsed[1], Low: parsed[2], Close: parsed[3],
		Closed: true, Source: domain.SourceHistdata,
	})
}
