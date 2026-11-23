//go:build integration

package integration

import (
	"context"
	"testing"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

func openStore(t *testing.T, schema string) *adapters.PostgresCandleStore {
	return openStoreOf(t, schema, domain.SourceSynthetic)
}

func openStoreOf(t *testing.T, schema string, source domain.Source) *adapters.PostgresCandleStore {
	t.Helper()
	settings, err := adapters.NewPostgresSettings(envOrDefault("DATABASE_HOST", defaultDatabase), databaseName, databaseName,
		secretPath("db_market_data_password"), schema)
	if err != nil {
		t.Fatal(err)
	}
	store, err := adapters.NewPostgresCandleStore(context.Background(), settings, source)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(store.Close)
	return store
}

func storeCandle(t *testing.T, minute int, high int64, closed bool, sequence uint64) domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	price := func(points int64) domain.Price {
		value, err := domain.NewPrice(points)
		if err != nil {
			t.Fatal(err)
		}
		return value
	}
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: timeframe, OpenTime: time.Date(2026, 1, 5, 0, minute, 0, 0, time.UTC),
		Open: price(108000), High: price(high), Low: price(107900), Close: price(108010), Closed: closed, Source: domain.SourceSynthetic,
	})
	if err != nil {
		t.Fatal(err)
	}
	versioned, err := candle.WithSequence(sequence)
	if err != nil {
		t.Fatal(err)
	}
	return versioned
}

func TestPostgresStoreUpsertKeepsTheHigherSequence(t *testing.T) {
	ctx := context.Background()
	store := openStore(t, isolatedSchema(t))
	if err := adapters.NewPostgresMigrator(store).Apply(ctx); err != nil {
		t.Fatal(err)
	}
	if err := adapters.NewPostgresMigrator(store).Apply(ctx); err != nil {
		t.Fatalf("a second run must find nothing to apply: %v", err)
	}
	key := domain.NewStreamKey(storeCandle(t, 0, 108100, false, 1).Instrument(), storeCandle(t, 0, 108100, false, 1).Timeframe())
	if highest, err := store.MaxSequence(ctx, key); err != nil || highest != 0 {
		t.Fatalf("empty stream: %d %v", highest, err)
	}
	if _, found, err := store.LatestClosedOpenTime(ctx, key); err != nil || found {
		t.Fatalf("empty stream has no closed candle: %v %v", found, err)
	}

	for _, version := range []domain.Candle{
		storeCandle(t, 0, 108100, false, 5),
		storeCandle(t, 0, 108300, true, 9),
		storeCandle(t, 0, 108200, false, 7), // lower than the stored 9: must not replace it
	} {
		if err := store.Save(ctx, version); err != nil {
			t.Fatal(err)
		}
	}
	batch := []domain.Candle{storeCandle(t, 1, 108100, true, 10), storeCandle(t, 2, 108100, true, 11), storeCandle(t, 3, 108100, false, 12)}
	if err := store.SaveAll(ctx, batch); err != nil {
		t.Fatal(err)
	}

	query, err := application.NewCandleQuery(application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1", Limit: "3"})
	if err != nil {
		t.Fatal(err)
	}
	got, err := store.Query(ctx, query)
	if err != nil || len(got) != 3 || !got[0].OpenTime().Equal(batch[0].OpenTime()) || !got[2].OpenTime().Equal(batch[2].OpenTime()) {
		t.Fatalf("most recent three, oldest first: %v %v", got, err)
	}
	all, _ := application.NewCandleQuery(application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1", From: "2026-01-05T00:00:00Z", To: "2026-01-05T00:01:00Z"})
	first, err := store.Query(ctx, all)
	if err != nil || len(first) != 1 || first[0].Sequence() != 9 || first[0].High().Points() != 108300 || !first[0].IsClosed() {
		t.Fatalf("the higher sequence wins: %v %v", first, err)
	}
	if highest, _ := store.MaxSequence(ctx, key); highest != 12 {
		t.Errorf("highest sequence %d", highest)
	}
	latest, found, err := store.LatestClosedOpenTime(ctx, key)
	if err != nil || !found || !latest.Equal(batch[1].OpenTime()) {
		t.Errorf("latest closed %s %v %v", latest, found, err)
	}
	if err := store.Ping(ctx); err != nil {
		t.Error(err)
	}
}
