package adapters

import (
	"context"
	"testing"
	"time"
)

func TestGeneratorFeedRejectsBadInterval(t *testing.T) {
	if _, err := NewGeneratorFeed(newGenerator(t, 4), 3, 0, &fakeClock{}); err == nil {
		t.Error("zero interval must be rejected")
	}
}

func TestGeneratorFeedHistoryIsClosedContiguousAndChained(t *testing.T) {
	provider, _ := NewGeneratorFeed(newGenerator(t, 4), 5, time.Second, &fakeClock{})
	history, err := provider.History()
	if err != nil || len(history) != 5 {
		t.Fatal(err, len(history))
	}
	for i, candle := range history {
		if !candle.IsClosed() || candle.Sequence() != 0 {
			t.Errorf("candle %d must be closed and unsequenced", i)
		}
		if i > 0 && (candle.Open() != history[i-1].Close() || !candle.OpenTime().Equal(history[i-1].OpenTime().Add(time.Minute))) {
			t.Errorf("candle %d does not continue candle %d", i, i-1)
		}
	}
}

func TestGeneratorFeedLiveContinuesAfterHistoryAtTheConfiguredPace(t *testing.T) {
	clock := &fakeClock{now: time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)}
	provider, _ := NewGeneratorFeed(newGenerator(t, 4), 5, 2*time.Second, clock)
	history, _ := provider.History()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	live := provider.Live(ctx, history[4].OpenTime().Add(time.Minute))
	var versions []time.Time
	var closes int
	for i := 0; i < 9; i++ {
		candle := <-live
		versions = append(versions, candle.OpenTime())
		if candle.IsClosed() {
			closes++
		}
		if i == 0 && (candle.Open() != history[4].Close() || !candle.OpenTime().Equal(history[4].OpenTime().Add(time.Minute))) {
			t.Error("first live candle must continue the history")
		}
	}
	if closes != 2 || !versions[3].Equal(versions[0]) || versions[4].Equal(versions[3]) {
		t.Errorf("4 versions per candle expected, closes=%d", closes)
	}
	waits := clock.Waits()
	if len(waits) < 8 || waits[0] != 500*time.Millisecond || waits[1] != 500*time.Millisecond {
		t.Errorf("versions must be spread evenly: %v", waits)
	}
}

func TestGeneratorFeedLiveStopsWhenContextEnds(t *testing.T) {
	provider, _ := NewGeneratorFeed(newGenerator(t, 4), 1, time.Second, &fakeClock{})
	ctx, cancel := context.WithCancel(context.Background())
	live := provider.Live(ctx, time.Date(2026, 1, 5, 0, 1, 0, 0, time.UTC))
	<-live
	cancel()
	for range live { // drains until the channel is closed
	}
}

func TestGeneratorFeedLiveStartsAtTheRequestedCandle(t *testing.T) {
	clock := &fakeClock{now: time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)}
	provider, _ := NewGeneratorFeed(newGenerator(t, 4), 5, 2*time.Second, clock)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	from := time.Date(2026, 1, 5, 0, 8, 0, 0, time.UTC)

	candle := <-provider.Live(ctx, from)

	if !candle.OpenTime().Equal(from) || candle.IsClosed() {
		t.Errorf("first live version opens at %s closed=%v", candle.OpenTime(), candle.IsClosed())
	}
	if waits := clock.Waits(); len(waits) == 0 || waits[0] != 500*time.Millisecond {
		t.Errorf("pace is relative to the start of Live: %v", waits)
	}
}

func TestGeneratorFeedLiveRejectsATimeThatIsNoCandleOpen(t *testing.T) {
	provider, _ := NewGeneratorFeed(newGenerator(t, 4), 5, time.Second, &fakeClock{})
	for _, from := range []time.Time{time.Date(2026, 1, 5, 0, 0, 30, 0, time.UTC), time.Date(2026, 1, 4, 23, 59, 0, 0, time.UTC)} {
		if _, open := <-provider.Live(context.Background(), from); open {
			t.Errorf("%s must yield no candles", from)
		}
		if provider.Err() == nil {
			t.Errorf("%s must be reported as an error", from)
		}
	}
}
