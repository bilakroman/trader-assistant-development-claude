package application

import (
	"context"
	"errors"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

type replayFixture struct {
	startup  *ReplayStartup
	store    *fakeStore
	status   *SourceStatus
	counters *SequenceCounters
}

func newReplayStartup(t *testing.T, imported *fakeImported, store *fakeStore, policy string, start time.Time) *replayFixture {
	t.Helper()
	restart, err := domain.NewRestartPolicy(policy)
	if err != nil {
		t.Fatal(err)
	}
	served, counters, status := testServed(t, "M5", "M15", "H1"), NewSequenceCounters(), newStatus(t, "replay")
	startup := NewReplayStartup(imported, store, served, counters, status, NewAggregateBackfill(store, served, counters, testLogger()),
		restart, start, testLogger())
	return &replayFixture{startup: startup, store: store, status: status, counters: counters}
}

func storeMinutes(t *testing.T, store *fakeStore, from, to int) {
	t.Helper()
	for minute := from; minute < to; minute++ {
		candle, err := histdataMinute(t, minute).WithSequence(uint64(minute + 1))
		if err != nil {
			t.Fatal(err)
		}
		if err := store.Save(context.Background(), candle); err != nil {
			t.Fatal(err)
		}
	}
}

func TestReplayStartupWithoutImportedDataFailsNamingTheImportCommand(t *testing.T) {
	fixture := newReplayStartup(t, &fakeImported{}, newFakeStore(), "from-start", time.Time{})

	_, err := fixture.startup.Load(context.Background())

	if !errors.Is(err, ErrNoImportedData) || !contains(err.Error(), "make import-histdata") {
		t.Errorf("got %v", err)
	}
}

func contains(text, part string) bool {
	for position := 0; position+len(part) <= len(text); position++ {
		if text[position:position+len(part)] == part {
			return true
		}
	}
	return false
}

func TestReplayStartupReportsReadErrors(t *testing.T) {
	fixture := newReplayStartup(t, &fakeImported{err: errBroker}, newFakeStore(), "from-start", time.Time{})

	if _, err := fixture.startup.Load(context.Background()); !errors.Is(err, errBroker) {
		t.Errorf("got %v", err)
	}
}

func TestRule2FromStartErasesTheReplayedCandlesAndKeepsTheSequences(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 6)
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 0, 1, 2, 3, 4, 5, 6, 7)}, store, "from-start", time.Time{})

	next, err := fixture.startup.Load(context.Background())

	if err != nil {
		t.Fatal(err)
	}
	if !next.Equal(testStart) || len(store.stored(testKey(t, "M1"))) != 0 || len(store.erased) != 1 {
		t.Errorf("next %s, stored %d, erased %d", next, len(store.stored(testKey(t, "M1"))), len(store.erased))
	}
	if got := fixture.counters.Next(testKey(t, "M1")); got != 7 {
		t.Errorf("rule 2: the sequence continues after 6, got %d", got)
	}
	if snapshot := fixture.status.Snapshot(); snapshot.CursorTime != "" || snapshot.DataFirstTime != "2026-01-05T00:00:00Z" || snapshot.DataLastTime != "2026-01-05T00:07:00Z" {
		t.Errorf("status %+v", snapshot)
	}
}

func TestRule2FromStartBeginsAtTheConfiguredStartTime(t *testing.T) {
	start := testStart.Add(3 * time.Minute)
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 0, 1, 2, 3, 4)}, newFakeStore(), "from-start", start)

	next, err := fixture.startup.Load(context.Background())

	if err != nil || !next.Equal(start) {
		t.Errorf("next %s err %v", next, err)
	}
}

func TestRule2AStartTimeBeforeTheDataBeginsAtTheFirstCandle(t *testing.T) {
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 5, 6)}, newFakeStore(), "from-start", testStart)

	next, err := fixture.startup.Load(context.Background())

	if err != nil || !next.Equal(testStart.Add(5*time.Minute)) {
		t.Errorf("next %s err %v", next, err)
	}
}

func TestRule2ContinueResumesAfterTheLastStoredM1Candle(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 7)
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 0, 1, 2, 3, 4, 5, 6, 7, 8)}, store, "continue", time.Time{})

	next, err := fixture.startup.Load(context.Background())

	if err != nil {
		t.Fatal(err)
	}
	if !next.Equal(testStart.Add(7*time.Minute)) || len(store.erased) != 0 || len(store.stored(testKey(t, "M1"))) != 7 {
		t.Errorf("next %s erased %d", next, len(store.erased))
	}
	if got := fixture.status.Snapshot().CursorTime; got != "2026-01-05T00:06:00Z" {
		t.Errorf("cursor %q", got)
	}
}

func TestRule2ContinueWithoutStoredCandlesBehavesAsFromStart(t *testing.T) {
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 2, 3)}, newFakeStore(), "continue", time.Time{})

	next, err := fixture.startup.Load(context.Background())

	if err != nil || !next.Equal(testStart.Add(2*time.Minute)) {
		t.Errorf("next %s err %v", next, err)
	}
}

func TestRule9StartupBuildsTheAggregatesThatAreMissingFromStoredM1Candles(t *testing.T) {
	store := newFakeStore()
	storeMinutes(t, store, 0, 12)
	fixture := newReplayStartup(t, &fakeImported{candles: histdataMinutes(t, 0, 1, 2)}, store, "continue", time.Time{})

	if _, err := fixture.startup.Load(context.Background()); err != nil {
		t.Fatal(err)
	}

	if got := len(store.stored(testKey(t, "M5"))); got != 3 {
		t.Errorf("M5 candles %d", got)
	}
	if got := len(store.stored(testKey(t, "H1"))); got != 1 || store.stored(testKey(t, "H1"))[0].IsClosed() {
		t.Errorf("H1 candles %d, the hour is still open", got)
	}
}
