package adapters

import (
	"context"
	"errors"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

var replayStart = time.Date(2025, 3, 7, 20, 0, 0, 0, time.UTC)

// memoryImported serves imported candles from a slice and counts the reads, so batches can be checked.
type memoryImported struct {
	candles []domain.Candle
	limits  []int
	err     error
}

func (m *memoryImported) Bounds(context.Context, domain.Instrument) (time.Time, time.Time, bool, error) {
	return time.Time{}, time.Time{}, false, nil
}

func (m *memoryImported) From(_ context.Context, _ domain.Instrument, from time.Time, limit int) ([]domain.Candle, error) {
	m.limits = append(m.limits, limit)
	if m.err != nil {
		return nil, m.err
	}
	var batch []domain.Candle
	for _, candle := range m.candles {
		if !candle.OpenTime().Before(from) && len(batch) < limit {
			batch = append(batch, candle)
		}
	}
	return batch, nil
}

func (m *memoryImported) Between(context.Context, domain.Instrument, time.Time, time.Time, int) ([]domain.Candle, error) {
	return nil, nil
}

func importedMinutes(t *testing.T, count int) []domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	m1, _ := domain.NewTimeframe("M1")
	candles := make([]domain.Candle, 0, count)
	for minute := 0; minute < count; minute++ {
		price, _ := domain.NewPrice(108000 + int64(minute))
		candle, err := domain.NewCandle(domain.CandleParts{
			Instrument: instrument, Timeframe: m1, OpenTime: replayStart.Add(time.Duration(minute) * time.Minute),
			Open: price, High: price, Low: price, Close: price, Closed: true, Source: domain.SourceHistdata,
		})
		if err != nil {
			t.Fatal(err)
		}
		candles = append(candles, candle)
	}
	return candles
}

func collect(live <-chan domain.Candle) []domain.Candle {
	var received []domain.Candle
	for candle := range live {
		received = append(received, candle)
	}
	return received
}

func newReplayFeed(t *testing.T, imported *memoryImported, perSecond uint64, clock *fakeClock) *ReplayFeed {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	return NewReplayFeed(imported, instrument, perSecond, clock)
}

func TestReplayFeedEmitsEveryImportedCandleInOrderAndEnds(t *testing.T) {
	imported := &memoryImported{candles: importedMinutes(t, 5)}
	feed := newReplayFeed(t, imported, 0, &fakeClock{})

	received := collect(feed.Live(context.Background(), replayStart))

	if len(received) != 5 || feed.Err() != nil {
		t.Fatalf("received %d err %v", len(received), feed.Err())
	}
	for position := 1; position < len(received); position++ {
		if !received[position].OpenTime().After(received[position-1].OpenTime()) {
			t.Error("candles must be in open_time order")
		}
	}
}

func TestReplayFeedStartsAtTheFirstCandleAtOrAfterFrom(t *testing.T) {
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 5)}, 0, &fakeClock{})

	received := collect(feed.Live(context.Background(), replayStart.Add(3*time.Minute)))

	if len(received) != 2 || !received[0].OpenTime().Equal(replayStart.Add(3*time.Minute)) {
		t.Errorf("received %d", len(received))
	}
}

func TestReplayFeedWithNothingToReplayEndsAtOnce(t *testing.T) {
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 3)}, 0, &fakeClock{})

	received := collect(feed.Live(context.Background(), replayStart.Add(time.Hour)))

	if len(received) != 0 || feed.Err() != nil {
		t.Errorf("received %d err %v", len(received), feed.Err())
	}
}

func TestRule3ReplayFeedReadsBatchesOfAtMostOneThousandRows(t *testing.T) {
	imported := &memoryImported{candles: importedMinutes(t, 2500)}
	feed := newReplayFeed(t, imported, 0, &fakeClock{})

	received := collect(feed.Live(context.Background(), replayStart))

	if len(received) != 2500 {
		t.Fatalf("received %d", len(received))
	}
	if len(imported.limits) != 4 {
		t.Errorf("2500 rows are read in 3 batches plus one empty read, got %d reads", len(imported.limits))
	}
	for _, limit := range imported.limits {
		if limit > 1000 {
			t.Errorf("batch limit %d", limit)
		}
	}
}

func TestRule4ReplayFeedPacesCandlesFromTheStartWithoutDrift(t *testing.T) {
	clock := &fakeClock{now: time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)}
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 4)}, 5, clock)

	collect(feed.Live(context.Background(), replayStart))

	waits := clock.Waits()
	if len(waits) != 3 {
		t.Fatalf("the first candle is due at once, the other three after 200 ms each: %v", waits)
	}
	for _, wait := range waits {
		if wait != 200*time.Millisecond {
			t.Errorf("waits %v", waits)
		}
	}
}

func TestRule4ReplayFeedWithAThirdOfASecondPerCandleDoesNotAccumulateRoundingError(t *testing.T) {
	clock := &fakeClock{now: time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)}
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 4)}, 3, clock)
	started := clock.Now()

	collect(feed.Live(context.Background(), replayStart))

	if got := clock.Now().Sub(started); got != time.Second {
		t.Errorf("the fourth candle at 3 per second is due exactly one second after the start, got %s", got)
	}
}

func TestRule4ReplayFeedWithRateZeroNeverPauses(t *testing.T) {
	clock := &fakeClock{}
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 50)}, 0, clock)

	collect(feed.Live(context.Background(), replayStart))

	if len(clock.Waits()) != 0 {
		t.Errorf("waits %v", clock.Waits())
	}
}

func TestReplayFeedReportsAReadFailure(t *testing.T) {
	failure := errors.New("database down")
	feed := newReplayFeed(t, &memoryImported{err: failure}, 0, &fakeClock{})

	received := collect(feed.Live(context.Background(), replayStart))

	if len(received) != 0 || !errors.Is(feed.Err(), failure) {
		t.Errorf("received %d err %v", len(received), feed.Err())
	}
}

func TestReplayFeedStopsWhenTheContextEndsWithoutAnError(t *testing.T) {
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, 100)}, 0, &fakeClock{})
	ctx, cancel := context.WithCancel(context.Background())
	live := feed.Live(ctx, replayStart)
	<-live
	cancel()

	for range live { // drains until the channel is closed
	}

	if feed.Err() != nil {
		t.Errorf("a stop is not a failure: %v", feed.Err())
	}
}
