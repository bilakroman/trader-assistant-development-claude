package application

import (
	"context"
	"errors"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

func importedQuery(t *testing.T, timeframe string, from, to time.Time, limit string) ImportedCandleQuery {
	t.Helper()
	query, err := NewImportedCandleQuery(RawImportedCandleQuery{
		Instrument: "EURUSD", Timeframe: timeframe,
		From: from.Format(time.RFC3339), To: to.Format(time.RFC3339), Limit: limit,
	})
	if err != nil {
		t.Fatal(err)
	}
	return query
}

func newImportedHistory(t *testing.T, mode string, candles []domain.Candle) *ImportedCandleHistory {
	t.Helper()
	parsed, err := domain.NewMarketMode(mode)
	if err != nil {
		t.Fatal(err)
	}
	return NewImportedCandleHistory(&fakeImported{candles: candles}, parsed)
}

func minutesRange(from, to int) []int {
	minutes := make([]int, 0, to-from)
	for minute := from; minute < to; minute++ {
		minutes = append(minutes, minute)
	}
	return minutes
}

func TestImportedHistoryReturnsM1CandlesAsImportedWithSequenceOne(t *testing.T) {
	history := newImportedHistory(t, "replay", histdataMinutes(t, 0, 1, 2, 3))

	candles, err := history.Find(context.Background(), importedQuery(t, "M1", testStart.Add(time.Minute), testStart.Add(3*time.Minute), ""))

	if err != nil || len(candles) != 2 {
		t.Fatalf("%v %d", err, len(candles))
	}
	if candles[0].Close().Points() != histdataMinute(t, 1).Close().Points() || candles[0].Sequence() != 1 || !candles[0].IsClosed() {
		t.Errorf("first candle %+v", candles[0])
	}
}

func TestImportedHistoryAggregatesWithGapsAndClosesTheLastCandleAtTheEndOfTheData(t *testing.T) {
	minutes := append(minutesRange(0, 3), minutesRange(7, 9)...)
	history := newImportedHistory(t, "replay", histdataMinutes(t, minutes...))

	candles, err := history.Find(context.Background(), importedQuery(t, "M5", testStart, testStart.Add(time.Hour), ""))

	if err != nil || len(candles) != 2 {
		t.Fatalf("%v %d", err, len(candles))
	}
	for _, candle := range candles {
		if !candle.IsClosed() {
			t.Errorf("only closed candles are returned: %s", candle.OpenTime())
		}
	}
	if !candles[1].OpenTime().Equal(testStart.Add(5*time.Minute)) || candles[1].Open().Points() != histdataMinute(t, 7).Open().Points() {
		t.Errorf("second candle opens %s at %s", candles[1].Open(), candles[1].OpenTime())
	}
}

func TestImportedHistoryReturnsTheOldestCandlesUpToTheLimit(t *testing.T) {
	history := newImportedHistory(t, "replay", histdataMinutes(t, minutesRange(0, 40)...))

	candles, err := history.Find(context.Background(), importedQuery(t, "M5", testStart, testStart.Add(time.Hour), "3"))

	if err != nil || len(candles) != 3 || !candles[0].OpenTime().Equal(testStart) || !candles[2].OpenTime().Equal(testStart.Add(10*time.Minute)) {
		t.Fatalf("%v %d", err, len(candles))
	}
}

func TestImportedHistoryAggregatesAcrossPagesOfTheReader(t *testing.T) {
	history := newImportedHistory(t, "replay", histdataMinutes(t, minutesRange(0, 2*importedPageSize+500)...))

	candles, err := history.Find(context.Background(), importedQuery(t, "H1", testStart, testStart.Add(48*time.Hour), ""))

	if err != nil {
		t.Fatal(err)
	}
	if len(candles) != 42 {
		t.Fatalf("2500 minutes are 41 full hours and 40 minutes: %d candles", len(candles))
	}
	if candles[0].High().Points() != histdataMinute(t, 59).High().Points() {
		t.Errorf("first hour high %s", candles[0].High())
	}
}

func TestImportedHistoryOfH1ClosesAnHourWithAMissingLastMinuteByTheNextHour(t *testing.T) {
	minutes := append(minutesRange(0, 59), minutesRange(120, 125)...)
	history := newImportedHistory(t, "replay", histdataMinutes(t, minutes...))

	candles, err := history.Find(context.Background(), importedQuery(t, "H1", testStart, testStart.Add(4*time.Hour), ""))

	if err != nil || len(candles) != 2 || !candles[1].OpenTime().Equal(testStart.Add(2*time.Hour)) {
		t.Fatalf("%v: the missing hour 01:00 yields no candle (%d candles)", err, len(candles))
	}
}

func TestImportedHistoryStartsAtTheFirstIntervalThatBeginsAtOrAfterFrom(t *testing.T) {
	history := newImportedHistory(t, "replay", histdataMinutes(t, minutesRange(0, 20)...))

	candles, err := history.Find(context.Background(), importedQuery(t, "M5", testStart.Add(time.Minute), testStart.Add(time.Hour), ""))

	if err != nil || len(candles) != 3 || !candles[0].OpenTime().Equal(testStart.Add(5*time.Minute)) {
		t.Fatalf("%v %d", err, len(candles))
	}
}

func TestImportedHistoryIsNotAvailableInGeneratorMode(t *testing.T) {
	history := newImportedHistory(t, "generator", histdataMinutes(t, 0))

	_, err := history.Find(context.Background(), importedQuery(t, "M1", testStart, testStart.Add(time.Hour), ""))

	if !errors.Is(err, ErrImportedDataUnavailable) {
		t.Errorf("got %v", err)
	}
}

func TestImportedHistoryOfAnInstrumentThatWasNotImportedIsUnknown(t *testing.T) {
	history := newImportedHistory(t, "replay", nil)

	_, err := history.Find(context.Background(), importedQuery(t, "M1", testStart, testStart.Add(time.Hour), ""))

	if !errors.Is(err, ErrNoImportedData) {
		t.Errorf("got %v", err)
	}
}

func TestImportedHistoryReportsReadErrors(t *testing.T) {
	parsed, _ := domain.NewMarketMode("replay")
	history := NewImportedCandleHistory(&fakeImported{err: errBroker}, parsed)

	if _, err := history.Find(context.Background(), importedQuery(t, "M5", testStart, testStart.Add(time.Hour), "")); !errors.Is(err, errBroker) {
		t.Errorf("got %v", err)
	}
}

func TestNewImportedCandleQueryRequiresFromAndTo(t *testing.T) {
	_, err := NewImportedCandleQuery(RawImportedCandleQuery{Instrument: "EURUSD", Timeframe: "M1"})

	var invalid *QueryValidationError
	if !errors.As(err, &invalid) || len(invalid.Violations) != 2 {
		t.Errorf("got %v", err)
	}
}

func TestNewImportedCandleQueryLimits(t *testing.T) {
	raw := RawImportedCandleQuery{Instrument: "EURUSD", Timeframe: "H1", From: "2026-01-05T00:00:00Z", To: "2026-01-06T00:00:00Z"}
	query, err := NewImportedCandleQuery(raw)
	if err != nil || query.Limit() != DefaultImportedLimit || query.Timeframe().String() != "H1" || query.Instrument().String() != "EURUSD" {
		t.Fatalf("defaults: %v", err)
	}
	if !query.From().Equal(testStart) || !query.To().Equal(testStart.Add(24*time.Hour)) {
		t.Errorf("bounds %s %s", query.From(), query.To())
	}
	for _, limit := range []string{"0", "5001", "ten"} {
		raw.Limit = limit
		if _, err := NewImportedCandleQuery(raw); err == nil {
			t.Errorf("limit %q must be rejected", limit)
		}
	}
	raw.Limit = "5000"
	if query, err = NewImportedCandleQuery(raw); err != nil || query.Limit() != 5000 {
		t.Errorf("the largest limit is accepted: %v", err)
	}
}
