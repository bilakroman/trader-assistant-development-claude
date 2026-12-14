package application

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

type ingestorFixture struct {
	provider  *fakeProvider
	store     *fakeStore
	publisher *recordingPublisher
	metrics   *recordingMetrics
	status    *SourceStatus
	events    []string
}

func newIngestor(t *testing.T, provider *fakeProvider, store *fakeStore) (*CandleIngestor, *ingestorFixture) {
	t.Helper()
	fixture := &ingestorFixture{provider: provider, store: store, publisher: &recordingPublisher{}, metrics: newRecordingMetrics()}
	store.events, fixture.publisher.events = &fixture.events, &fixture.events
	served, counters := testServed(t, "M5", "M15"), NewSequenceCounters()
	loader, err := NewHistoryLoader(provider, store, served, counters, NewAggregateBackfill(store, served, counters, testLogger()), testLogger())
	if err != nil {
		t.Fatal(err)
	}
	fixture.status = newStatus(t, "generator")
	ingestor, err := NewCandleIngestor(provider, loader, store, fixture.publisher, counters, fixture.metrics, served, fixture.status, NewReplayControl(fixture.status, testLogger()), testLogger())
	if err != nil {
		t.Fatal(err)
	}
	return ingestor, fixture
}

func indexOfEvent(events []string, prefix string) int {
	for position, event := range events {
		if strings.HasPrefix(event, prefix) {
			return position
		}
	}
	return -1
}

func TestPrepareLoadsHistoryWithoutPublishing(t *testing.T) {
	ingestor, fixture := newIngestor(t, &fakeProvider{history: closedMinutes(t, 0, 15)}, newFakeStore())
	if ingestor.HistoryLoaded() {
		t.Fatal("not loaded yet")
	}

	if err := ingestor.Prepare(context.Background()); err != nil {
		t.Fatal(err)
	}

	if !ingestor.HistoryLoaded() || len(fixture.publisher.published) != 0 || indexOfEvent(fixture.events, "publish") >= 0 {
		t.Errorf("loaded=%v published=%d events=%v", ingestor.HistoryLoaded(), len(fixture.publisher.published), fixture.events)
	}
}

func TestPrepareReportsLoadErrors(t *testing.T) {
	ingestor, _ := newIngestor(t, &fakeProvider{err: errBroker}, newFakeStore())
	if err := ingestor.Prepare(context.Background()); !errors.Is(err, errBroker) || ingestor.HistoryLoaded() {
		t.Errorf("got %v loaded=%v", err, ingestor.HistoryLoaded())
	}
}

func TestRunRequiresPrepare(t *testing.T) {
	ingestor, _ := newIngestor(t, &fakeProvider{}, newFakeStore())
	if err := ingestor.Run(context.Background()); !errors.Is(err, ErrNotPrepared) {
		t.Errorf("got %v", err)
	}
}

func TestRunStoresTheVersionsOfTheReadyCandlesTogetherBeforePublishingThemInOrder(t *testing.T) {
	provider := &fakeProvider{
		history: closedMinutes(t, 0, 15),
		live:    []domain.Candle{testCandle(t, 15, false), testCandle(t, 15, true)},
	}
	ingestor, fixture := newIngestor(t, provider, newFakeStore())
	_ = ingestor.Prepare(context.Background())
	fixture.events = fixture.events[:0]

	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	// The two versions are ready together: one batch, stored before it is published, in the order of the versions.
	want := []string{"store M1", "store M5", "store M15", "store M1", "store M5", "store M15",
		"publish M1", "publish M5", "publish M15", "publish M1", "publish M5", "publish M15"}
	if len(fixture.events) != len(want) {
		t.Fatalf("events %v", fixture.events)
	}
	for position := range want {
		if fixture.events[position] != want[position] {
			t.Fatalf("events %v", fixture.events)
		}
	}
	if !provider.liveFrom.Equal(testStart.Add(15 * time.Minute)) {
		t.Errorf("live starts at %s", provider.liveFrom)
	}
	if fixture.metrics.published["M1"] != 2 || fixture.metrics.published["M5"] != 2 || fixture.metrics.closed != 1 {
		t.Errorf("metrics %+v", fixture.metrics)
	}
}

func TestRunContinuesSequencesPerKeyAfterTheHistory(t *testing.T) {
	provider := &fakeProvider{history: closedMinutes(t, 0, 15), live: []domain.Candle{testCandle(t, 15, true)}}
	ingestor, fixture := newIngestor(t, provider, newFakeStore())
	_ = ingestor.Prepare(context.Background())

	_ = ingestor.Run(context.Background())

	got := map[string]uint64{}
	for _, candle := range fixture.publisher.published {
		got[candle.Timeframe().String()] = candle.Sequence()
	}
	if got["M1"] != 16 || got["M5"] != 4 || got["M15"] != 2 {
		t.Errorf("sequences %v", got)
	}
}

func TestRunAggregatesTheIntervalInProgressAfterARestart(t *testing.T) {
	store := newFakeStore()
	first, _ := newIngestor(t, &fakeProvider{history: closedMinutes(t, 0, 12)}, store)
	_ = first.Prepare(context.Background())
	provider := &fakeProvider{live: []domain.Candle{testCandle(t, 12, false)}}
	second, fixture := newIngestor(t, provider, store)
	_ = second.Prepare(context.Background())

	if err := second.Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	var m15 domain.Candle
	for _, candle := range fixture.publisher.published {
		if candle.Timeframe().String() == "M15" {
			m15 = candle
		}
	}
	if m15.Open().Points() != testCandle(t, 0, true).Open().Points() || m15.High().Points() != testCandle(t, 12, true).High().Points() || m15.IsClosed() {
		t.Errorf("M15 after restart: open %s high %s closed %v", m15.Open(), m15.High(), m15.IsClosed())
	}
	if m15.Sequence() != 2 {
		t.Errorf("the open M15 candle continues at sequence 2, got %d", m15.Sequence())
	}
}

func TestRunContinuesAfterPublishFailure(t *testing.T) {
	provider := &fakeProvider{history: closedMinutes(t, 0, 15), live: []domain.Candle{testCandle(t, 15, true), testCandle(t, 16, true)}}
	ingestor, fixture := newIngestor(t, provider, newFakeStore())
	fixture.publisher.err = errBroker
	_ = ingestor.Prepare(context.Background())
	storedByTheHistory := len(fixture.store.saves)

	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	if len(fixture.store.saves)-storedByTheHistory != 6 || fixture.metrics.published["M1"] != 0 {
		t.Errorf("saves %d published %v", len(fixture.store.saves), fixture.metrics.published)
	}
}

func TestRunCountsStoreErrorsAndDoesNotPublishTheVersion(t *testing.T) {
	provider := &fakeProvider{history: closedMinutes(t, 0, 15), live: []domain.Candle{testCandle(t, 15, true)}}
	ingestor, fixture := newIngestor(t, provider, newFakeStore())
	_ = ingestor.Prepare(context.Background())
	fixture.store.saveError = errBroker

	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}

	if fixture.metrics.failures != 1 || len(fixture.publisher.published) != 0 || fixture.metrics.closed != 0 {
		t.Errorf("failures %d published %d", fixture.metrics.failures, len(fixture.publisher.published))
	}
}

func TestRule4RunKeepsGoingAcrossAGapInTheM1Feed(t *testing.T) {
	provider := &fakeProvider{history: closedMinutes(t, 0, 16), live: []domain.Candle{testCandle(t, 18, true)}}
	ingestor, _ := newIngestor(t, provider, newFakeStore())
	_ = ingestor.Prepare(context.Background())

	if err := ingestor.Run(context.Background()); err != nil {
		t.Errorf("a source with gaps is allowed: %v", err)
	}
}
