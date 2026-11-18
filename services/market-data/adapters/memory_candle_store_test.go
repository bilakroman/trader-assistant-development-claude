package adapters

import (
	"context"
	"testing"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

func versionOf(t *testing.T, generator *domain.Generator, index uint64, step int, sequence uint64) domain.Candle {
	t.Helper()
	candle, err := generator.Candle(index, step)
	if err != nil {
		t.Fatal(err)
	}
	versioned, _ := candle.WithSequence(sequence)
	return versioned
}

func query(t *testing.T, raw application.RawCandleQuery) application.CandleQuery {
	t.Helper()
	q, err := application.NewCandleQuery(raw)
	if err != nil {
		t.Fatal(err)
	}
	return q
}

func m1Query(t *testing.T) application.CandleQuery {
	return query(t, application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1"})
}

func TestMemoryStoreReplacesOnlyWithAHigherSequence(t *testing.T) {
	generator := newGenerator(t, 4)
	store := NewMemoryCandleStore()
	ctx := context.Background()
	_ = store.Save(ctx, versionOf(t, generator, 0, 1, 5))
	_ = store.Save(ctx, versionOf(t, generator, 0, 4, 7))
	_ = store.Save(ctx, versionOf(t, generator, 0, 2, 6))

	got, err := store.Query(ctx, m1Query(t))

	if err != nil || len(got) != 1 || got[0].Sequence() != 7 || !got[0].IsClosed() {
		t.Errorf("got %v %v", got, err)
	}
}

func TestMemoryStoreSaveAllStoresEveryVersion(t *testing.T) {
	generator := newGenerator(t, 4)
	store := NewMemoryCandleStore()
	var batch []domain.Candle
	for i := uint64(0); i < 5; i++ {
		batch = append(batch, versionOf(t, generator, i, 4, i+1))
	}

	if err := store.SaveAll(context.Background(), batch); err != nil {
		t.Fatal(err)
	}

	got, _ := store.Query(context.Background(), m1Query(t))
	if len(got) != 5 || got[0].Sequence() != 1 || got[4].Sequence() != 5 {
		t.Errorf("got %v", got)
	}
}

func TestMemoryStoreRangeAndLimitReturnMostRecentOfRange(t *testing.T) {
	generator := newGenerator(t, 4)
	store := NewMemoryCandleStore()
	for i := uint64(0); i < 20; i++ {
		_ = store.Save(context.Background(), versionOf(t, generator, i, 4, i+1))
	}
	raw := application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1", From: "2026-01-05T00:05:00Z", To: "2026-01-05T00:15:00Z", Limit: "3"}

	got, _ := store.Query(context.Background(), query(t, raw))

	if len(got) != 3 || !got[0].OpenTime().Equal(time.Date(2026, 1, 5, 0, 12, 0, 0, time.UTC)) || !got[2].OpenTime().Equal(time.Date(2026, 1, 5, 0, 14, 0, 0, time.UTC)) {
		t.Errorf("got %v", got)
	}
}

func TestMemoryStoreUnknownStreamIsEmpty(t *testing.T) {
	store := NewMemoryCandleStore()
	_ = store.Save(context.Background(), versionOf(t, newGenerator(t, 4), 0, 4, 1))
	for _, raw := range []application.RawCandleQuery{{Instrument: "GBPUSD", Timeframe: "M1"}, {Instrument: "EURUSD", Timeframe: "M5"}} {
		if got, _ := store.Query(context.Background(), query(t, raw)); got == nil || len(got) != 0 {
			t.Errorf("%v: got %v", raw, got)
		}
	}
}

func TestMemoryStoreMaxSequenceAndLatestClosed(t *testing.T) {
	generator := newGenerator(t, 4)
	store := NewMemoryCandleStore()
	ctx := context.Background()
	key := domain.NewStreamKey(versionOf(t, generator, 0, 4, 1).Instrument(), versionOf(t, generator, 0, 4, 1).Timeframe())
	if highest, _ := store.MaxSequence(ctx, key); highest != 0 {
		t.Errorf("empty stream has highest %d", highest)
	}
	if _, found, _ := store.LatestClosedOpenTime(ctx, key); found {
		t.Error("empty stream has no closed candle")
	}
	_ = store.Save(ctx, versionOf(t, generator, 0, 4, 1))
	_ = store.Save(ctx, versionOf(t, generator, 1, 4, 2))
	_ = store.Save(ctx, versionOf(t, generator, 2, 1, 3))

	highest, _ := store.MaxSequence(ctx, key)
	latest, found, _ := store.LatestClosedOpenTime(ctx, key)

	if highest != 3 || !found || !latest.Equal(time.Date(2026, 1, 5, 0, 1, 0, 0, time.UTC)) {
		t.Errorf("highest %d latest %s found %v", highest, latest, found)
	}
}

func TestMemoryStorePingSucceeds(t *testing.T) {
	if err := NewMemoryCandleStore().Ping(context.Background()); err != nil {
		t.Error(err)
	}
}
