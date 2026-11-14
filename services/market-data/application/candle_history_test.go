package application

import (
	"testing"

	"trader-assistant/market-data/domain"
)

func TestCandleHistoryFindDelegatesToStore(t *testing.T) {
	want := []domain.Candle{testCandle(t, 0, true)}
	history := NewCandleHistory(&recordingStore{result: want})
	query, _ := NewCandleQuery(validRaw())
	got := history.Find(query)
	if len(got) != 1 || got[0] != want[0] {
		t.Errorf("got %v", got)
	}
}

func TestCandleSnapshotRendersWireShape(t *testing.T) {
	candle, _ := testCandle(t, 3, true).WithSequence(9)
	snapshot := NewCandleSnapshot(candle)
	want := CandleSnapshot{
		Instrument: "EURUSD", Timeframe: "M1", OpenTime: "2026-01-05T00:03:00Z",
		Open: "1.08000", High: "1.08000", Low: "1.08000", Close: "1.08000", IsClosed: true, Source: "synthetic", Sequence: 9,
	}
	if snapshot != want {
		t.Errorf("got %+v", snapshot)
	}
}
