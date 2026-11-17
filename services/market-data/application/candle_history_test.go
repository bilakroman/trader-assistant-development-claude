package application

import (
	"context"
	"errors"
	"testing"
)

func newHistory(t *testing.T, store *fakeStore) *CandleHistory {
	t.Helper()
	return NewCandleHistory(store, testServed(t, "M5"))
}

func rawFor(instrument, timeframe string) RawCandleQuery {
	return RawCandleQuery{Instrument: instrument, Timeframe: timeframe}
}

func TestCandleHistoryFindReadsTheStore(t *testing.T) {
	store := newFakeStore()
	_ = store.SaveAll(context.Background(), closedMinutes(t, 0, 3))
	query, _ := NewCandleQuery(rawFor("EURUSD", "M1"))

	got, err := newHistory(t, store).Find(context.Background(), query)

	if err != nil || len(got) != 3 {
		t.Errorf("got %d candles, %v", len(got), err)
	}
}

func TestCandleHistoryFindRejectsStreamsNotServed(t *testing.T) {
	for _, raw := range []RawCandleQuery{rawFor("GBPUSD", "M1"), rawFor("EURUSD", "M15")} {
		query, _ := NewCandleQuery(raw)
		if _, err := newHistory(t, newFakeStore()).Find(context.Background(), query); !errors.Is(err, ErrStreamNotServed) {
			t.Errorf("%v: got %v", raw, err)
		}
	}
}

func TestCandleHistoryFindReportsStoreErrors(t *testing.T) {
	store := newFakeStore()
	store.readError = errBroker
	query, _ := NewCandleQuery(rawFor("EURUSD", "M1"))

	if _, err := newHistory(t, store).Find(context.Background(), query); !errors.Is(err, errBroker) {
		t.Errorf("got %v", err)
	}
}

func TestCandleSnapshotRendersWireShape(t *testing.T) {
	candle, _ := testCandle(t, 3, true).WithSequence(9)
	snapshot := NewCandleSnapshot(candle)
	want := CandleSnapshot{
		Instrument: "EURUSD", Timeframe: "M1", OpenTime: "2026-01-05T00:03:00Z",
		Open: "1.08003", High: "1.08013", Low: "1.07993", Close: "1.08004", IsClosed: true, Source: "synthetic", Sequence: 9,
	}
	if snapshot != want {
		t.Errorf("got %+v", snapshot)
	}
}

func TestCandleRangeQueryIsHalfOpenAndKeepsItsKey(t *testing.T) {
	key := testKey(t, "M1")
	from, to := testStart, testStart.Add(15*60e9)
	query, err := NewCandleRangeQuery(key, from, to, 15)

	if err != nil {
		t.Fatal(err)
	}
	gotFrom, hasFrom := query.From()
	gotTo, hasTo := query.To()
	if query.Key() != key || !hasFrom || !hasTo || !gotFrom.Equal(from) || !gotTo.Equal(to) || query.Limit() != 15 {
		t.Errorf("query %+v", query)
	}
	if _, err := NewCandleRangeQuery(key, from, to, 0); err == nil {
		t.Error("limit 0 must be rejected")
	}
	open, _ := NewCandleQuery(rawFor("EURUSD", "M1"))
	if _, has := open.From(); has {
		t.Error("an open query has no lower bound")
	}
	if _, has := open.To(); has {
		t.Error("an open query has no upper bound")
	}
}
