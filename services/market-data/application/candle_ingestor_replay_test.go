package application

import (
	"context"
	"errors"
	"fmt"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

// fixedStartup starts a feed at a fixed time without touching the store.
type fixedStartup struct{ next time.Time }

func (s fixedStartup) Load(context.Context) (time.Time, error) { return s.next, nil }

func newReplayIngestor(t *testing.T, feed *fakeProvider, store *fakeStore) (*CandleIngestor, *ingestorFixture) {
	t.Helper()
	fixture := &ingestorFixture{provider: feed, store: store, publisher: &recordingPublisher{}, metrics: newRecordingMetrics()}
	store.events, fixture.publisher.events = &fixture.events, &fixture.events
	served, counters := testServed(t, "M5", "M15", "H1"), NewSequenceCounters()
	fixture.status = newStatus(t, "replay")
	ingestor, err := NewCandleIngestor(feed, fixedStartup{next: testStart}, store, fixture.publisher, counters, fixture.metrics, served, fixture.status, NewReplayControl(fixture.status, testLogger()), testLogger())
	if err != nil {
		t.Fatal(err)
	}
	return ingestor, fixture
}

func runReplay(t *testing.T, minutes ...int) *ingestorFixture {
	t.Helper()
	ingestor, fixture := newReplayIngestor(t, &fakeProvider{live: histdataMinutes(t, minutes...)}, newFakeStore())
	if err := ingestor.Prepare(context.Background()); err != nil {
		t.Fatal(err)
	}
	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}
	return fixture
}

// requireStreamRules checks rules 2, 3 and 4 of market.candles.v1 on the published messages, per key.
func requireStreamRules(t *testing.T, published []domain.Candle) {
	t.Helper()
	lastSequence := map[domain.StreamKey]uint64{}
	lastOpenTime := map[domain.StreamKey]time.Time{}
	closedAt := map[domain.StreamKey]map[time.Time]bool{}
	for position, candle := range published {
		key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
		if candle.Sequence() <= lastSequence[key] {
			t.Errorf("rule 2: message %d of %s has sequence %d after %d", position, key, candle.Sequence(), lastSequence[key])
		}
		lastSequence[key] = candle.Sequence()
		if candle.OpenTime().Before(lastOpenTime[key]) {
			t.Errorf("rule 4: message %d of %s opens at %s, earlier than %s", position, key, candle.OpenTime(), lastOpenTime[key])
		}
		lastOpenTime[key] = candle.OpenTime()
		if closedAt[key] == nil {
			closedAt[key] = map[time.Time]bool{}
		}
		if closedAt[key][candle.OpenTime()] {
			t.Errorf("rule 3: message %d of %s is a version of the candle at %s after it was closed", position, key, candle.OpenTime())
		}
		closedAt[key][candle.OpenTime()] = candle.IsClosed()
	}
}

func describe(published []domain.Candle) []string {
	described := make([]string, 0, len(published))
	for _, candle := range published {
		state := "open"
		if candle.IsClosed() {
			state = "closed"
		}
		described = append(described, fmt.Sprintf("%s@%s %s", candle.Timeframe(), candle.OpenTime().Format("15:04"), state))
	}
	return described
}

func requireSequence(t *testing.T, published []domain.Candle, want ...string) {
	t.Helper()
	got := describe(published)
	if len(got) != len(want) {
		t.Fatalf("published %v, want %v", got, want)
	}
	for position := range want {
		if got[position] != want[position] {
			t.Fatalf("published %v, want %v", got, want)
		}
	}
}

func TestRule8ReplayPublishesAnM1CandleAsOneClosedMessage(t *testing.T) {
	fixture := runReplay(t, 0)

	first := fixture.publisher.published[0]
	if first.Timeframe().String() != "M1" || !first.IsClosed() || first.Source() != domain.SourceHistdata {
		t.Errorf("first message %s closed=%v source=%s", first.Timeframe(), first.IsClosed(), first.Source())
	}
	for _, candle := range fixture.publisher.published {
		if candle.Timeframe().IsBase() && !candle.IsClosed() {
			t.Error("an M1 candle is never published as an update")
		}
	}
}

func TestRule6AfterOneM1VersionTheAggregatesFollowInTheOrderM5M15H1(t *testing.T) {
	fixture := runReplay(t, 0, 1)

	requireSequence(t, fixture.publisher.published[:4], "M1@00:00 closed", "M5@00:00 open", "M15@00:00 open", "H1@00:00 open")
	requireSequence(t, fixture.publisher.published[4:8], "M1@00:01 closed", "M5@00:00 open", "M15@00:00 open", "H1@00:00 open")
}

func TestRule6AClosedAggregateFollowsEveryM1CandleOfItsInterval(t *testing.T) {
	fixture := runReplay(t, 0, 1, 2, 3, 5)

	published := describe(fixture.publisher.published)
	closedM5 := indexOf(published, "M5@00:00 closed")
	lastOfInterval := indexOf(published, "M1@00:03 closed")
	closingM1 := indexOf(published, "M1@00:05 closed")
	if closedM5 < 0 || closedM5 < lastOfInterval || closedM5 < closingM1 {
		t.Fatalf("M5@00:00 closes after M1@00:03 and after M1@00:05 has been published: %v", published)
	}
	if indexOf(published, "M5@00:05 open") < closedM5 {
		t.Errorf("rule 3: the new candle's version never precedes the close of the previous one: %v", published)
	}
}

func indexOf(items []string, wanted string) int {
	for position, item := range items {
		if item == wanted {
			return position
		}
	}
	return -1
}

func TestRule4ReplayWithGapsKeepsEveryKeyContiguousOrLaterNeverEarlier(t *testing.T) {
	fixture := runReplay(t, 0, 1, 2, 10, 11, 130)

	requireStreamRules(t, fixture.publisher.published)
}

func TestRule2SequencesIncreasePerKeyAcrossAllVersions(t *testing.T) {
	fixture := runReplay(t, 0, 1, 2, 3, 4, 5, 6)

	requireStreamRules(t, fixture.publisher.published)
	last := map[string]uint64{}
	for _, candle := range fixture.publisher.published {
		last[candle.Timeframe().String()] = candle.Sequence()
	}
	if last["M1"] != 7 || last["M5"] < 7 || last["H1"] < 7 {
		t.Errorf("last sequences %v", last)
	}
}

func TestRule9AtTheEndOfTheDataEveryOpenAggregateIsClosedAndNothingMoreIsPublished(t *testing.T) {
	fixture := runReplay(t, 0, 1)

	published := describe(fixture.publisher.published)
	tail := published[len(published)-3:]
	want := []string{"M5@00:00 closed", "M15@00:00 closed", "H1@00:00 closed"}
	for position := range want {
		if tail[position] != want[position] {
			t.Fatalf("the data ended with %v, want %v", tail, want)
		}
	}
	if !isFinished(fixture.status) || fixture.metrics.finished != 1 {
		t.Errorf("finished=%v metric=%d", isFinished(fixture.status), fixture.metrics.finished)
	}
}

func TestRule9TheEndOfTheDataOwesNothingWhenEveryIntervalClosedByItsLastSlot(t *testing.T) {
	fixture := runReplay(t, 56, 57, 58, 59)

	published := describe(fixture.publisher.published)
	if got := published[len(published)-1]; got != "H1@00:00 closed" {
		t.Fatalf("last message %s", got)
	}
	closedH1 := 0
	for _, entry := range published {
		if entry == "H1@00:00 closed" {
			closedH1++
		}
	}
	if closedH1 != 1 {
		t.Errorf("the closing is published once, not again by the flush: %v", published)
	}
}

func TestReplayWithoutAnyCandleIsFinishedFromTheStartWithoutACursor(t *testing.T) {
	fixture := runReplay(t)

	if len(fixture.publisher.published) != 0 || !isFinished(fixture.status) {
		t.Errorf("published %d finished=%v", len(fixture.publisher.published), isFinished(fixture.status))
	}
	if fixture.status.Snapshot().CursorTime != "" {
		t.Error("no cursor before the first candle")
	}
}

func TestReplayCursorIsTheOpenTimeOfTheLastPublishedM1Candle(t *testing.T) {
	fixture := runReplay(t, 0, 1, 7)

	if got := fixture.status.Snapshot().CursorTime; got != "2026-01-05T00:07:00Z" {
		t.Errorf("cursor %q", got)
	}
	if fixture.metrics.closed != 3 {
		t.Errorf("closed M1 candles %d", fixture.metrics.closed)
	}
}

func TestRunReportsAFeedFailureAndDoesNotFinish(t *testing.T) {
	feed := &fakeProvider{live: histdataMinutes(t, 0), feedErr: errBroker}
	ingestor, fixture := newReplayIngestor(t, feed, newFakeStore())
	_ = ingestor.Prepare(context.Background())

	err := ingestor.Run(context.Background())

	if !errors.Is(err, errBroker) || isFinished(fixture.status) {
		t.Errorf("err=%v finished=%v", err, isFinished(fixture.status))
	}
}

func TestRunDoesNotFinishWhenTheContextEnds(t *testing.T) {
	ingestor, fixture := newReplayIngestor(t, &fakeProvider{live: histdataMinutes(t, 0)}, newFakeStore())
	_ = ingestor.Prepare(context.Background())
	ctx, cancel := context.WithCancel(context.Background())
	cancel()

	if err := ingestor.Run(ctx); err != nil {
		t.Fatal(err)
	}

	if isFinished(fixture.status) || fixture.metrics.finished != 0 {
		t.Error("a stop is not the end of the data")
	}
}

func TestReplayStoresOnlyWhatWasPublishedUpToTheCursor(t *testing.T) {
	fixture := runReplay(t, 0, 1, 2)

	if got := len(fixture.store.stored(testKey(t, "M1"))); got != 3 {
		t.Errorf("stored M1 candles %d", got)
	}
}

func isFinished(status *SourceStatus) bool {
	return status.Snapshot().State == "finished"
}

func TestReplayBacklogIsStoredAndPublishedInBatchesWithoutChangingTheStream(t *testing.T) {
	minutes := make([]int, 0, 130)
	for minute := 0; minute < 130; minute++ {
		minutes = append(minutes, minute)
	}
	fixture := runReplay(t, minutes...)

	// 130 ready candles: batches of at most maxBatchCandles, plus the closing at the end of the data.
	if got, want := fixture.store.batches, 130/maxBatchCandles+1+1; got != want {
		t.Errorf("store batches %d, want %d", got, want)
	}
	requireStreamRules(t, fixture.publisher.published)
	if got := fixture.status.Snapshot().CursorTime; got != "2026-01-05T02:09:00Z" {
		t.Errorf("cursor %q", got)
	}
	if fixture.metrics.closed != 130 || fixture.metrics.published["M1"] != 130 {
		t.Errorf("closed %d published %v", fixture.metrics.closed, fixture.metrics.published)
	}
	published := describe(fixture.publisher.published)
	for position, want := range []string{"M1@00:00 closed", "M5@00:00 open", "M15@00:00 open", "H1@00:00 open", "M1@00:01 closed"} {
		if published[position] != want {
			t.Fatalf("batching keeps the order of the versions: %v", published[:8])
		}
	}
}
