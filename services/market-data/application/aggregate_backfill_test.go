package application

import (
	"context"
	"errors"
	"testing"

	"trader-assistant/market-data/domain"
)

func newBackfill(t *testing.T, store *fakeStore, counters *SequenceCounters, codes ...string) *AggregateBackfill {
	t.Helper()
	return NewAggregateBackfill(store, testServed(t, codes...), counters, testLogger())
}

func TestBackfillBuildsClosedAggregatesAndKeepsTheLastIntervalOpen(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 12)

	if err := newBackfill(t, store, NewSequenceCounters(), "M5", "M15").Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	m5 := store.stored(testKey(t, "M5"))
	if len(m5) != 3 || !m5[0].IsClosed() || !m5[1].IsClosed() || m5[2].IsClosed() {
		t.Fatalf("M5 candles %d", len(m5))
	}
	if m15 := store.stored(testKey(t, "M15")); len(m15) != 1 || m15[0].IsClosed() {
		t.Errorf("M15 candles %d", len(m15))
	}
	for position, candle := range m5 {
		if candle.Sequence() != uint64(position+1) {
			t.Errorf("M5 candle %d has sequence %d", position, candle.Sequence())
		}
	}
}

func TestBackfillLeavesATimeframeThatHasClosedCandlesAlone(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 12)
	counters := NewSequenceCounters()
	backfill := newBackfill(t, store, counters, "M5")
	_ = backfill.Run(context.Background())
	before := len(store.saves)

	if err := backfill.Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	if len(store.stored(testKey(t, "M5"))) != 3 || store.batches != 1 || len(store.saves) != before {
		t.Errorf("the second run must change nothing: batches %d", store.batches)
	}
}

func TestBackfillToleratesGapsInTheStoredM1Candles(t *testing.T) {
	store := newFakeStore()
	for _, minute := range []int{0, 1, 7, 8} {
		candle, _ := histdataMinute(t, minute).WithSequence(uint64(minute + 1))
		_ = store.Save(context.Background(), candle)
	}

	if err := newBackfill(t, store, NewSequenceCounters(), "M5").Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	m5 := store.stored(testKey(t, "M5"))
	if len(m5) != 2 || !m5[0].IsClosed() || m5[1].IsClosed() {
		t.Errorf("M5 candles %d: the first interval closes with the arrival of the second", len(m5))
	}
}

func TestBackfillWithoutM1CandlesStoresNothing(t *testing.T) {
	store := newFakeStore()

	if err := newBackfill(t, store, NewSequenceCounters(), "M5").Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	if len(store.stored(testKey(t, "M5"))) != 0 {
		t.Error("nothing to build from")
	}
}

func TestBackfillReportsStoreErrors(t *testing.T) {
	store := newFakeStore()
	store.readError = errBroker

	if err := newBackfill(t, store, NewSequenceCounters(), "M5").Run(context.Background()); !errors.Is(err, errBroker) {
		t.Errorf("got %v", err)
	}
}

func TestBackfillNumbersTheCandlesAfterTheRestoredCounters(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 5)
	counters := NewSequenceCounters()
	counters.Restore(domain.NewStreamKey(testServed(t, "M5").Instrument(), testTimeframe(t, "M5")), 40)

	if err := newBackfill(t, store, counters, "M5").Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	if got := store.stored(testKey(t, "M5"))[0].Sequence(); got != 41 {
		t.Errorf("sequence %d", got)
	}
}
