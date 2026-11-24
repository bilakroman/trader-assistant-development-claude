//go:build integration

package integration

import (
	"context"
	"os"
	"path/filepath"
	"testing"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/domain"
)

const (
	firstMigration      = "0001_create_candles.sql"
	migrationsDirectory = "../adapters/migrations"
)

// TestIterationThreeMigrationKeepsTheRowsOfIterationTwo builds the database as iteration 2 left it (the first
// migration applied, candles stored) and starts the new migrations on top of it.
func TestIterationThreeMigrationKeepsTheRowsOfIterationTwo(t *testing.T) {
	ctx := context.Background()
	schema := isolatedSchema(t)
	script, err := os.ReadFile(filepath.Join(migrationsDirectory, firstMigration))
	if err != nil {
		t.Fatal(err)
	}
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(ctx) }()
	for _, statement := range []string{
		"SET search_path TO " + schema,
		string(script),
		"CREATE TABLE schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())",
		"INSERT INTO schema_migrations (version) VALUES ('" + firstMigration + "')",
		`INSERT INTO candles (instrument, timeframe, open_time, open, high, low, close, is_closed, source, sequence) VALUES
		 ('EURUSD', 'M1', '2026-01-05T00:00:00Z', 1.08, 1.081, 1.079, 1.0805, true, 'synthetic', 7),
		 ('EURUSD', 'M1', '2026-01-05T00:01:00Z', 1.0805, 1.082, 1.08, 1.081, true, 'synthetic', 9),
		 ('EURUSD', 'M5', '2026-01-05T00:00:00Z', 1.08, 1.082, 1.079, 1.081, false, 'synthetic', 4)`,
	} {
		if _, err := connection.Exec(ctx, statement); err != nil {
			t.Fatalf("%s: %v", statement, err)
		}
	}

	store := openStoreOf(t, schema, domain.SourceSynthetic)
	if err := adapters.NewPostgresMigrator(store).Apply(ctx); err != nil {
		t.Fatal(err)
	}

	if got := rowCount(t, schema, "candles", "source = 'synthetic'"); got != 3 {
		t.Errorf("the rows of iteration 2 are kept: %d", got)
	}
	if got := rowCount(t, schema, "candles", "volume IS NULL"); got != 3 {
		t.Errorf("their volume is absent: %d", got)
	}
	key := domain.NewStreamKey(mustInstrument(t, "EURUSD"), mustTimeframe(t, "M1"))
	if highest, err := store.MaxSequence(ctx, key); err != nil || highest != 9 {
		t.Errorf("the highest sequence of the stream is taken over: %d %v", highest, err)
	}
	if _, err := connection.Exec(ctx, `INSERT INTO candles (instrument, timeframe, open_time, open, high, low, close, is_closed, source, sequence)
		VALUES ('EURUSD', 'M1', '2026-01-05T00:00:00Z', 1.03, 1.04, 1.02, 1.035, true, 'histdata', 10)`); err != nil {
		t.Errorf("a histdata candle may share the time of a synthetic one: %v", err)
	}
	if got := rowCount(t, schema, "stream_sequences", "true"); got != 2 {
		t.Errorf("stream_sequences has %d rows, one per stream", got)
	}
}

func mustInstrument(t *testing.T, code string) domain.Instrument {
	t.Helper()
	instrument, err := domain.NewInstrument(code)
	if err != nil {
		t.Fatal(err)
	}
	return instrument
}

func mustTimeframe(t *testing.T, code string) domain.Timeframe {
	t.Helper()
	timeframe, err := domain.NewTimeframe(code)
	if err != nil {
		t.Fatal(err)
	}
	return timeframe
}
