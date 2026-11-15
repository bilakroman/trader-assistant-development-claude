package adapters

import (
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

func TestMemoryStoreRejectsBadCapacity(t *testing.T) {
	if _, err := NewMemoryCandleStore(0); err == nil {
		t.Error("capacity 0 must be rejected")
	}
}

func TestMemoryStoreReplacesVersionOfSameCandle(t *testing.T) {
	generator := newGenerator(t, 4)
	store, _ := NewMemoryCandleStore(10)
	store.Append(versionOf(t, generator, 0, 1, 1))
	store.Append(versionOf(t, generator, 0, 4, 2))
	got := store.Query(query(t, application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1"}))
	if len(got) != 1 || got[0].Sequence() != 2 || !got[0].IsClosed() {
		t.Errorf("got %v", got)
	}
}

func TestMemoryStoreDropsOldestWhenFull(t *testing.T) {
	generator := newGenerator(t, 4)
	store, _ := NewMemoryCandleStore(3)
	for i := uint64(0); i < 5; i++ {
		store.Append(versionOf(t, generator, i, 4, i+1))
	}
	got := store.Query(query(t, application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1"}))
	if len(got) != 3 || got[0].Sequence() != 3 || got[2].Sequence() != 5 {
		t.Errorf("got %v", got)
	}
}

func TestMemoryStoreRangeAndLimitReturnMostRecentOfRange(t *testing.T) {
	generator := newGenerator(t, 4)
	store, _ := NewMemoryCandleStore(100)
	for i := uint64(0); i < 20; i++ {
		store.Append(versionOf(t, generator, i, 4, i+1))
	}
	raw := application.RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1", From: "2026-01-05T00:05:00Z", To: "2026-01-05T00:15:00Z", Limit: "3"}
	got := store.Query(query(t, raw))
	if len(got) != 3 || !got[0].OpenTime().Equal(time.Date(2026, 1, 5, 0, 12, 0, 0, time.UTC)) || !got[2].OpenTime().Equal(time.Date(2026, 1, 5, 0, 14, 0, 0, time.UTC)) {
		t.Errorf("got %v", got)
	}
}

func TestMemoryStoreUnknownStreamIsEmpty(t *testing.T) {
	store, _ := NewMemoryCandleStore(10)
	store.Append(versionOf(t, newGenerator(t, 4), 0, 4, 1))
	for _, raw := range []application.RawCandleQuery{{Instrument: "GBPUSD", Timeframe: "M1"}, {Instrument: "EURUSD", Timeframe: "M5"}} {
		if got := store.Query(query(t, raw)); got == nil || len(got) != 0 {
			t.Errorf("%v: got %v", raw, got)
		}
	}
}
