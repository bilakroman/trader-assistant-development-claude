package application

import (
	"testing"

	"trader-assistant/market-data/domain"
)

func newAggregation(t *testing.T, codes ...string) *CandleAggregation {
	t.Helper()
	var timeframes []domain.Timeframe
	for _, code := range codes {
		timeframes = append(timeframes, testTimeframe(t, code))
	}
	aggregation, err := NewCandleAggregation(timeframes)
	if err != nil {
		t.Fatal(err)
	}
	return aggregation
}

func TestNewCandleAggregationRejectsM1(t *testing.T) {
	if _, err := NewCandleAggregation([]domain.Timeframe{testTimeframe(t, "M1")}); err == nil {
		t.Error("M1 cannot be aggregated")
	}
}

func TestAddYieldsOneVersionPerTimeframeInOrder(t *testing.T) {
	aggregation := newAggregation(t, "M5", "M15")

	versions, err := aggregation.Add(testCandle(t, 0, false))

	if err != nil || len(versions) != 2 {
		t.Fatalf("%v %d", err, len(versions))
	}
	if versions[0].Timeframe().String() != "M5" || versions[1].Timeframe().String() != "M15" || versions[0].IsClosed() {
		t.Errorf("%s %s", versions[0].Timeframe(), versions[1].Timeframe())
	}
}

func TestAddReplacesTheVersionOfTheSameM1Candle(t *testing.T) {
	aggregation := newAggregation(t, "M5")
	_, _ = aggregation.Add(testCandle(t, 0, true))
	_, _ = aggregation.Add(testCandle(t, 1, false))

	versions, err := aggregation.Add(testCandle(t, 1, true))

	if err != nil {
		t.Fatal(err)
	}
	if versions[0].Close().Points() != testCandle(t, 1, true).Close().Points() || versions[0].IsClosed() {
		t.Errorf("close %s closed %v", versions[0].Close(), versions[0].IsClosed())
	}
}

func TestAddClosesWithTheLastM1CandleAndStartsAFreshWindow(t *testing.T) {
	aggregation := newAggregation(t, "M5", "M15")
	var last []domain.Candle
	for minute := 0; minute < 5; minute++ {
		last, _ = aggregation.Add(testCandle(t, minute, true))
	}
	if !last[0].IsClosed() || last[1].IsClosed() {
		t.Fatalf("after 5 minutes M5 is closed, M15 is not: %v %v", last[0].IsClosed(), last[1].IsClosed())
	}

	next, err := aggregation.Add(testCandle(t, 5, false))

	if err != nil {
		t.Fatal(err)
	}
	if next[0].IsClosed() || next[0].Open().Points() != testCandle(t, 5, false).Open().Points() ||
		!next[0].OpenTime().Equal(testStart.Add(5*60*1e9)) {
		t.Errorf("new M5 window: open %s at %s", next[0].Open(), next[0].OpenTime())
	}
	if next[1].Open().Points() != testCandle(t, 0, true).Open().Points() {
		t.Error("the M15 window keeps its first M1 candle")
	}
}

func TestAddAcceptsAGapInsideAnIntervalAndLeavesItOut(t *testing.T) {
	aggregation := newAggregation(t, "M5")
	_, _ = aggregation.Add(testCandle(t, 0, true))

	versions, err := aggregation.Add(testCandle(t, 2, true))

	if err != nil || len(versions) != 1 || versions[0].Close().Points() != testCandle(t, 2, true).Close().Points() {
		t.Fatalf("a missing M1 candle is simply absent: %v %d", err, len(versions))
	}
}

func TestRule6PublicationOrderAfterOneM1VersionIsM5ThenM15ThenH1(t *testing.T) {
	aggregation := newAggregation(t, "M5", "M15", "H1")

	versions, err := aggregation.Add(testCandle(t, 0, true))

	if err != nil || len(versions) != 3 {
		t.Fatalf("%v %d", err, len(versions))
	}
	for position, want := range []string{"M5", "M15", "H1"} {
		if versions[position].Timeframe().String() != want {
			t.Errorf("position %d is %s, want %s", position, versions[position].Timeframe(), want)
		}
	}
}

func TestRule6ClosingVersionsOfALeftIntervalPrecedeTheNewVersionOfEachTimeframe(t *testing.T) {
	aggregation := newAggregation(t, "M5", "M15", "H1")
	_, _ = aggregation.Add(testCandle(t, 0, true))

	versions, err := aggregation.Add(testCandle(t, 20, true))

	if err != nil {
		t.Fatal(err)
	}
	var got []string
	for _, version := range versions {
		got = append(got, version.Timeframe().String()+map[bool]string{true: "+", false: "-"}[version.IsClosed()])
	}
	want := []string{"M5+", "M5-", "M15+", "M15-", "H1-"}
	if len(got) != len(want) {
		t.Fatalf("got %v, want %v", got, want)
	}
	for position := range want {
		if got[position] != want[position] {
			t.Fatalf("got %v, want %v", got, want)
		}
	}
}

func TestRule9FlushClosesEveryOpenTimeframeInOrder(t *testing.T) {
	aggregation := newAggregation(t, "M5", "M15", "H1")
	_, _ = aggregation.Add(testCandle(t, 0, true))
	_, _ = aggregation.Add(testCandle(t, 1, true))

	versions, err := aggregation.Flush()

	if err != nil || len(versions) != 3 {
		t.Fatalf("%v %d", err, len(versions))
	}
	for position, want := range []string{"M5", "M15", "H1"} {
		if versions[position].Timeframe().String() != want || !versions[position].IsClosed() {
			t.Errorf("position %d: %s closed=%v", position, versions[position].Timeframe(), versions[position].IsClosed())
		}
	}
	if again, _ := aggregation.Flush(); len(again) != 0 {
		t.Error("nothing is owed after the flush")
	}
}

func TestRule6PublicationOrderWithM3IsM3ThenM5ThenM15ThenH1WhateverTheConfiguredOrder(t *testing.T) {
	aggregation, err := NewCandleAggregation(testServed(t, "H1", "M15", "M5", "M3").Aggregated())
	if err != nil {
		t.Fatal(err)
	}

	versions, err := aggregation.Add(testCandle(t, 2, true))

	if err != nil || len(versions) != 4 {
		t.Fatalf("%v %d", err, len(versions))
	}
	for position, want := range []string{"M3", "M5", "M15", "H1"} {
		if versions[position].Timeframe().String() != want {
			t.Errorf("position %d is %s, want %s", position, versions[position].Timeframe(), want)
		}
	}
	if !versions[0].IsClosed() || versions[1].IsClosed() {
		t.Error("minute 2 is the last slot of the first M3 interval but not of M5")
	}
}
