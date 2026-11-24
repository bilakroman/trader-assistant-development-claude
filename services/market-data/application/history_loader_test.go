package application

import (
	"context"
	"errors"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

func newLoader(t *testing.T, provider GeneratedHistory, store CandleStore, counters *SequenceCounters) *HistoryLoader {
	t.Helper()
	loader, err := NewHistoryLoader(provider, store, testServed(t, "M5", "M15"), counters,
		NewAggregateBackfill(store, testServed(t, "M5", "M15"), counters, testLogger()), testLogger())
	if err != nil {
		t.Fatal(err)
	}
	return loader
}

func TestLoadGeneratesHistoryAndAggregatesIntoOneBatch(t *testing.T) {
	store, counters := newFakeStore(), NewSequenceCounters()
	loader := newLoader(t, &fakeProvider{history: closedMinutes(t, 0, 30)}, store, counters)

	next, err := loader.Load(context.Background())

	if err != nil {
		t.Fatal(err)
	}
	if !next.Equal(testStart.Add(30*time.Minute)) || store.batches != 1 {
		t.Errorf("next %s batches %d", next, store.batches)
	}
	for code, want := range map[string]int{"M1": 30, "M5": 6, "M15": 2} {
		stored := store.stored(testKey(t, code))
		if len(stored) != want {
			t.Fatalf("%s: %d rows, want %d", code, len(stored), want)
		}
		for index, candle := range stored {
			if candle.Sequence() != uint64(index+1) || !candle.IsClosed() {
				t.Errorf("%s row %d: sequence %d closed %v", code, index, candle.Sequence(), candle.IsClosed())
			}
		}
	}
	first := store.stored(testKey(t, "M15"))[0]
	if first.Close().Points() != testCandle(t, 14, true).Close().Points() || first.High().Points() != testCandle(t, 14, true).High().Points() {
		t.Errorf("M15 aggregate %s %s", first.High(), first.Close())
	}
}

func TestLoadStoresAnOpenAggregateForAPartialLastInterval(t *testing.T) {
	store := newFakeStore()
	loader := newLoader(t, &fakeProvider{history: closedMinutes(t, 0, 7)}, store, NewSequenceCounters())

	if _, err := loader.Load(context.Background()); err != nil {
		t.Fatal(err)
	}

	m5 := store.stored(testKey(t, "M5"))
	if len(m5) != 2 || !m5[0].IsClosed() || m5[1].IsClosed() {
		t.Errorf("M5 rows %d", len(m5))
	}
	if m15 := store.stored(testKey(t, "M15")); len(m15) != 1 || m15[0].IsClosed() {
		t.Errorf("M15 rows %d", len(m15))
	}
}

func TestLoadResumesAfterTheLastClosedM1AndRestoresSequences(t *testing.T) {
	store, counters := newFakeStore(), NewSequenceCounters()
	first := newLoader(t, &fakeProvider{history: closedMinutes(t, 0, 10)}, store, NewSequenceCounters())
	_, _ = first.Load(context.Background())
	inProgress, _ := testCandle(t, 10, false).WithSequence(11)
	_ = store.Save(context.Background(), inProgress)
	provider := &fakeProvider{err: errBroker}

	next, err := newLoader(t, provider, store, counters).Load(context.Background())

	if err != nil {
		t.Fatal(err)
	}
	if !next.Equal(testStart.Add(10 * time.Minute)) {
		t.Errorf("the candle in progress is generated again, next %s", next)
	}
	if counters.Next(testKey(t, "M1")) != 12 || counters.Next(testKey(t, "M5")) != 3 || counters.Next(testKey(t, "M15")) != 2 {
		t.Error("sequences must continue after the stored maximum of every key")
	}
}

func TestLoadReportsProviderAndStoreErrors(t *testing.T) {
	_, err := newLoader(t, &fakeProvider{err: errBroker}, newFakeStore(), NewSequenceCounters()).Load(context.Background())
	if !errors.Is(err, errBroker) {
		t.Errorf("provider error: %v", err)
	}
	failing := newFakeStore()
	failing.saveError = errBroker
	_, err = newLoader(t, &fakeProvider{history: closedMinutes(t, 0, 5)}, failing, NewSequenceCounters()).Load(context.Background())
	if !errors.Is(err, errBroker) {
		t.Errorf("store error: %v", err)
	}
	unreadable := newFakeStore()
	unreadable.readError = errBroker
	_, err = newLoader(t, &fakeProvider{}, unreadable, NewSequenceCounters()).Load(context.Background())
	if !errors.Is(err, errBroker) {
		t.Errorf("read error: %v", err)
	}
}

func TestLoadRejectsAnEmptyHistory(t *testing.T) {
	_, err := newLoader(t, &fakeProvider{}, newFakeStore(), NewSequenceCounters()).Load(context.Background())
	var invalid *domain.ValidationError
	if !errors.As(err, &invalid) {
		t.Errorf("got %v", err)
	}
}
