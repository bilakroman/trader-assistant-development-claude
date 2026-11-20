package adapters

import (
	"context"
	"errors"
	"fmt"
	"io"
	"time"

	"github.com/jackc/pgx/v5"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const (
	recordedStatement = `SELECT size_bytes, sha256, rows, first_time, last_time FROM import_files WHERE file_name = $1`

	replaceStatement = `DELETE FROM imported_candles WHERE instrument = $1`

	// Prices are staged as integer points and converted in the merge, so no decimal text crosses the COPY protocol.
	stagingStatement = `
CREATE TEMPORARY TABLE import_staging (
    open_time  timestamptz NOT NULL,
    open_pts   bigint NOT NULL,
    high_pts   bigint NOT NULL,
    low_pts    bigint NOT NULL,
    close_pts  bigint NOT NULL
) ON COMMIT DROP`

	stagingBoundsStatement = `SELECT min(open_time), max(open_time) FROM import_staging`

	analyzeStatement = `ANALYZE import_staging`

	// Rows that exist and differ are updated, rows that do not exist are inserted, equal rows are left alone. Two
	// set-based statements are several times faster than one INSERT .. ON CONFLICT on 700 000 rows (no speculative
	// insertion per row) and, in one transaction of the only writer, have the same effect.
	updateStatement = `
WITH changed AS (
    UPDATE imported_candles AS target
    SET open = staged.open_pts::numeric / 100000, high = staged.high_pts::numeric / 100000,
        low = staged.low_pts::numeric / 100000, close = staged.close_pts::numeric / 100000
    FROM import_staging AS staged
    WHERE target.instrument = $1 AND target.open_time = staged.open_time
      AND (target.open, target.high, target.low, target.close) IS DISTINCT FROM
          (staged.open_pts::numeric / 100000, staged.high_pts::numeric / 100000, staged.low_pts::numeric / 100000, staged.close_pts::numeric / 100000)
    RETURNING 1
)
SELECT count(*) FROM changed`

	insertStatement = `
WITH added AS (
    INSERT INTO imported_candles (instrument, open_time, open, high, low, close)
    SELECT $1, staged.open_time, staged.open_pts::numeric / 100000, staged.high_pts::numeric / 100000,
           staged.low_pts::numeric / 100000, staged.close_pts::numeric / 100000
    FROM import_staging AS staged
    WHERE NOT EXISTS (SELECT 1 FROM imported_candles AS target WHERE target.instrument = $1 AND target.open_time = staged.open_time)
    RETURNING 1
)
SELECT count(*) FROM added`

	recordStatement = `
INSERT INTO import_files (file_name, size_bytes, sha256, rows, first_time, last_time, imported_at)
VALUES ($1, $2, $3, $4, $5, $6, now())
ON CONFLICT (file_name) DO UPDATE
SET size_bytes = EXCLUDED.size_bytes, sha256 = EXCLUDED.sha256, rows = EXCLUDED.rows,
    first_time = EXCLUDED.first_time, last_time = EXCLUDED.last_time, imported_at = EXCLUDED.imported_at`
)

var stagingColumns = []string{"open_time", "open_pts", "high_pts", "low_pts", "close_pts"}

// PostgresImportStore loads CSV files into imported_candles with COPY and a merge, one transaction per file.
type PostgresImportStore struct {
	store *PostgresCandleStore
}

// NewPostgresImportStore uses the connection pool of the store.
func NewPostgresImportStore(store *PostgresCandleStore) *PostgresImportStore {
	return &PostgresImportStore{store: store}
}

// Recorded returns what import_files holds about the file.
func (s *PostgresImportStore) Recorded(ctx context.Context, fileName string) (application.ImportRecord, bool, error) {
	var (
		record      application.ImportRecord
		first, last time.Time
	)
	err := s.store.pool.QueryRow(ctx, recordedStatement, fileName).
		Scan(&record.Fingerprint.SizeBytes, &record.Fingerprint.SHA256, &record.Rows, &first, &last)
	if errors.Is(err, pgx.ErrNoRows) {
		return application.ImportRecord{}, false, nil
	}
	if err != nil {
		return application.ImportRecord{}, false, fmt.Errorf("read import record: %w", err)
	}
	record.FirstTime, record.LastTime = first.UTC(), last.UTC()
	return record, true, nil
}

// Import stages every candle of the reader, merges the staged rows into imported_candles and records the file.
// Any error, including a row of the reader that breaks the format, rolls the whole file back.
func (s *PostgresImportStore) Import(ctx context.Context, request application.ImportRequest, candles application.CandleReader) (counts application.ImportCounts, err error) {
	transaction, err := s.store.pool.Begin(ctx)
	if err != nil {
		return application.ImportCounts{}, fmt.Errorf("begin transaction: %w", err)
	}
	defer func() {
		if err != nil {
			// The original error is the one to report; a failed rollback only means the connection is gone.
			_ = transaction.Rollback(context.WithoutCancel(ctx))
		}
	}()
	instrument := request.File.Instrument.String()
	if request.Replace {
		if _, err = transaction.Exec(ctx, replaceStatement, instrument); err != nil {
			return application.ImportCounts{}, fmt.Errorf("replace imported candles: %w", err)
		}
	}
	if counts, err = s.stageAndMerge(ctx, transaction, instrument, candles); err != nil {
		return application.ImportCounts{}, err
	}
	if _, err = transaction.Exec(ctx, recordStatement, request.File.Name, request.Fingerprint.SizeBytes, request.Fingerprint.SHA256,
		counts.Rows, counts.FirstTime, counts.LastTime); err != nil {
		return application.ImportCounts{}, fmt.Errorf("record file: %w", err)
	}
	if err = transaction.Commit(ctx); err != nil {
		return application.ImportCounts{}, fmt.Errorf("commit import: %w", err)
	}
	return counts, nil
}

func (s *PostgresImportStore) stageAndMerge(ctx context.Context, transaction pgx.Tx, instrument string, candles application.CandleReader) (application.ImportCounts, error) {
	if _, err := transaction.Exec(ctx, stagingStatement); err != nil {
		return application.ImportCounts{}, fmt.Errorf("create staging table: %w", err)
	}
	source := &candleCopySource{reader: candles}
	copied, err := transaction.CopyFrom(ctx, pgx.Identifier{"import_staging"}, stagingColumns, source)
	if source.failure != nil {
		// The row that broke the file names file and line; the protocol error around it adds nothing.
		return application.ImportCounts{}, source.failure
	}
	if err != nil {
		return application.ImportCounts{}, fmt.Errorf("stage candles: %w", err)
	}
	if copied == 0 {
		return application.ImportCounts{}, errors.New("the file has no data rows")
	}
	counts := application.ImportCounts{Rows: copied}
	var first, last time.Time
	if err := transaction.QueryRow(ctx, stagingBoundsStatement).Scan(&first, &last); err != nil {
		return application.ImportCounts{}, fmt.Errorf("read staged bounds: %w", err)
	}
	counts.FirstTime, counts.LastTime = first.UTC(), last.UTC()
	if _, err := transaction.Exec(ctx, analyzeStatement); err != nil {
		return application.ImportCounts{}, fmt.Errorf("analyze staged candles: %w", err)
	}
	if err := transaction.QueryRow(ctx, updateStatement, instrument).Scan(&counts.Updated); err != nil {
		return application.ImportCounts{}, fmt.Errorf("update changed candles: %w", err)
	}
	if err := transaction.QueryRow(ctx, insertStatement, instrument).Scan(&counts.Inserted); err != nil {
		return application.ImportCounts{}, fmt.Errorf("insert new candles: %w", err)
	}
	counts.Unchanged = counts.Rows - counts.Inserted - counts.Updated
	return counts, nil
}

// candleCopySource feeds the rows of a CandleReader to COPY one at a time, so a file is never held in memory.
type candleCopySource struct {
	reader  application.CandleReader
	current domain.Candle
	failure error
}

func (c *candleCopySource) Next() bool {
	candle, err := c.reader.Next()
	if errors.Is(err, io.EOF) {
		return false
	}
	if err != nil {
		c.failure = err
		return false
	}
	c.current = candle
	return true
}

func (c *candleCopySource) Values() ([]any, error) {
	return []any{
		c.current.OpenTime(), c.current.Open().Points(), c.current.High().Points(), c.current.Low().Points(), c.current.Close().Points(),
	}, nil
}

func (c *candleCopySource) Err() error {
	return c.failure
}
